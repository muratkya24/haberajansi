from datetime import timedelta

import pytest

from haberajansi import prefs, timeutil
from haberajansi.bot import commands, render
from haberajansi.bot.context import BotContext
from haberajansi.config import ProviderSpec
from haberajansi.db import repo_bulletins, repo_llm, repo_state, repo_stories
from haberajansi.llm import registry, usage
from haberajansi.personalization import profile
from haberajansi.pipeline import run as run_mod
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item


@pytest.fixture
def ctx(conn, cfg, clock, messenger):
    sync_sources(conn, cfg.sources)
    started = []
    context = BotContext(conn=conn, cfg=cfg, messenger=messenger, start_bulletin=lambda: started.append(1) or True)
    context.started = started
    return context


def _last(messenger):
    return messenger.sent[-1].text


def _sent_bulletin(conn, *, must=2, skim=3, day_offset=0):
    """Gönderilmiş bir günlük bülten ve haberleri."""
    now = timeutil.now() - timedelta(days=day_offset)
    bulletin = repo_bulletins.create(conn, kind="daily", period_key=timeutil.local_date(now).isoformat(), dry_run=False,
                                     window_start=timeutil.iso(now - timedelta(days=1)), window_end=timeutil.iso(now))
    stories = []
    for n in range(must + skim):
        item = add_item(conn, "simonwillison", f"Haber {day_offset}-{n}")
        stories.append(repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone()))
    repo_bulletins.replace_entries(conn, bulletin.id, {"must": stories[:must], "skim": stories[must:]})
    repo_bulletins.replace_messages(conn, bulletin.id, [{"section": "header", "body": "başlık"}])
    repo_bulletins.update_stats(conn, bulletin, items_scanned=118, stories=96, messages=9)
    repo_bulletins.set_stage(conn, bulletin, "sent")
    conn.execute("UPDATE bulletins SET sent_at=? WHERE id=?", (timeutil.iso(now), bulletin.id))
    return repo_bulletins.get(conn, bulletin.id), stories


async def test_help_lists_registered_commands(ctx, messenger):
    await commands.dispatch(ctx, "yardim")
    text = _last(messenger)
    for name in ("start", "yardim", "bugun", "bulten", "durum", "maliyet", "saat", "dur", "devam", "profil"):
        assert f"/{name} ·" in text
    assert [name for name, _ in commands.menu()][:2] == ["start", "yardim"]
    assert all(name.replace("_", "").isalnum() and name == name.lower() for name, _ in commands.menu())
    assert ctx.conn.execute("SELECT data FROM events WHERE type='command'").fetchone()[0] == '{"name": "yardim"}'


async def test_today_before_and_after_bulletin(ctx, conn, messenger, clock):
    await commands.dispatch(ctx, "bugun")
    assert _last(messenger) == ("<b>Bugün · 5 Ekim Pazartesi</b>\nBülten saati: 08:00\n"
                                "Bülten: henüz gönderilmedi\nSeri: 0 gün")
    bulletin, stories = _sent_bulletin(conn)
    repo_state.toggle_read(conn, stories[0])
    repo_state.toggle_read(conn, stories[2])
    conn.execute("INSERT INTO try_tasks(story_id, bulletin_id, created_at, payload, status) VALUES(?, ?, ?, '{}', 'done')",
                 (stories[0], bulletin.id, timeutil.iso()))
    prefs.set_paused(conn, True)
    await commands.dispatch(ctx, "bugun")
    assert _last(messenger) == (
        "<b>Bugün · 5 Ekim Pazartesi</b>\nBülten saati: 08:00 (otomatik bülten duraklatılmış)\n"
        "Bülten: gönderildi (08:30)\nMutlaka oku: 1 / 2 okundu\nGöz at: 1 / 3 okundu\n"
        "Video: yok\nGörev: yapıldı\nSeri: 1 gün")


async def test_streak_counts_consecutive_days(conn, cfg, clock):
    sync_sources(conn, cfg.sources)
    for offset in (3, 2, 1):                       # üç gün önce, iki gün önce, dün
        clock.advance(days=-offset)
        _, stories = _sent_bulletin(conn)
        repo_state.toggle_read(conn, stories[0])
        clock.advance(days=offset)
    assert repo_state.read_streak(conn) == 3       # bugün henüz okunmadı, seri dünden sayılır
    _, stories = _sent_bulletin(conn)
    repo_state.toggle_read(conn, stories[-1])      # göz at haberi seriye sayılmaz
    assert repo_state.read_streak(conn) == 3
    repo_state.toggle_read(conn, stories[0])
    assert repo_state.read_streak(conn) == 4
    clock.advance(days=2)
    assert repo_state.read_streak(conn) == 0       # bir gün atlandı


async def test_bulletin_command_states(ctx, conn, messenger, monkeypatch):
    await commands.dispatch(ctx, "bulten")
    assert _last(messenger) == render.bulletin_preparing() and ctx.started == [1]
    monkeypatch.setattr(run_mod, "_running", True)
    await commands.dispatch(ctx, "bulten")
    assert _last(messenger) == "Zaten hazırlanıyor." and ctx.started == [1]
    monkeypatch.setattr(run_mod, "_running", False)
    ctx.start_bulletin = lambda: False
    await commands.dispatch(ctx, "bulten")
    assert _last(messenger) == "Zaten hazırlanıyor."
    bulletin, _ = _sent_bulletin(conn)
    await commands.dispatch(ctx, "bulten")
    assert _last(messenger) == "Bugünün bülteni gönderildi (08:30). Yeniden göndereyim mi?"
    assert messenger.sent[-1].keyboard[0][0].callback_data == f"resend:{bulletin.id}"
    ctx.start_bulletin = None
    conn.execute("UPDATE bulletins SET stage='composed'")
    await commands.dispatch(ctx, "bulten")
    assert _last(messenger) == render.bulletin_unavailable()


async def test_time_command(ctx, conn, cfg, messenger):
    await commands.dispatch(ctx, "saat")
    assert "Bülten saati: 08:00" in _last(messenger)
    for bad in ("25:00", "8", "08:60", "sabah", "08.30"):
        await commands.dispatch(ctx, "saat", bad)
        assert _last(messenger) == render.time_invalid()
    assert prefs.bulletin_time(conn, cfg) == "08:00"
    await commands.dispatch(ctx, "saat", " 7:05 ")
    assert _last(messenger) == "Bülten saati 07:05 oldu." and prefs.bulletin_time(conn, cfg) == "07:05"
    assert cfg.settings.bulletin.time == "08:00"                # dosyadaki varsayılan değişmez


async def test_pause_and_resume(ctx, conn, messenger):
    await commands.dispatch(ctx, "dur")
    assert prefs.is_paused(conn) and "duraklatıldı" in _last(messenger)
    await commands.dispatch(ctx, "start")
    assert "duraklatılmış" in _last(messenger)
    await commands.dispatch(ctx, "devam")
    assert not prefs.is_paused(conn) and "08:00" in _last(messenger)


async def test_profile_show_and_change(ctx, conn, cfg, messenger):
    await commands.dispatch(ctx, "profil")
    assert cfg.profile.splitlines()[0][:20] in _last(messenger).replace("&amp;", "&")
    await commands.dispatch(ctx, "profil", "Docker & <RAG> öğreniyorum.")
    assert profile.profile_text(conn, cfg) == "Docker & <RAG> öğreniyorum."
    await commands.dispatch(ctx, "profil")
    assert "Docker &amp; &lt;RAG&gt; öğreniyorum." in _last(messenger)
    await commands.dispatch(ctx, "profil", "x" * 1501)
    assert _last(messenger) == "Profil en çok 1.500 karakter olabilir."
    assert profile.profile_text(conn, cfg) == "Docker & <RAG> öğreniyorum."


async def test_status_report(ctx, conn, cfg, messenger):
    await commands.dispatch(ctx, "durum")
    text = _last(messenger)
    assert "Sürüm: 0.1.0" in text and "Son bülten: henüz yok" in text and "Bozuk kaynak yok." in text
    assert "• hizli: gemini-3.5-flash-lite" in text and "• yedek-ucuz: gemini-3.1-flash-lite" in text
    bulletin, _ = _sent_bulletin(conn)
    repo_bulletins.add_notice(conn, bulletin, "Bugün 2 kaynak çekilemedi.")
    conn.execute("UPDATE sources SET fail_streak_days=4 WHERE key='lobsters-ai'")
    prefs.set_paused(conn, True)
    await commands.dispatch(ctx, "durum")
    text = _last(messenger)
    assert "Son bülten: 5 Ekim, gönderildi 08:30 · 118 madde, 96 haber, 9 mesaj" in text
    assert "<i>Not: Bugün 2 kaynak çekilemedi.</i>" in text and "Otomatik bülten: duraklatılmış" in text
    assert "Bozuk kaynaklar: Lobsters (4 gün)" in text
    conn.execute("UPDATE bulletins SET stage='triaged', error='triaged: RuntimeError: <bozuk>'")
    await commands.dispatch(ctx, "durum")
    assert "değerlendirildi" in _last(messenger) and "<i>Hata: triaged: RuntimeError: &lt;bozuk&gt;</i>" in _last(messenger)


async def test_cost_matches_llm_calls(ctx, conn, cfg, messenger):
    await commands.dispatch(ctx, "maliyet")
    assert "Bu ay henüz model çağrısı yok." in _last(messenger) and "İstek: 0 / 250" in _last(messenger)
    cfg.models.providers["deneme"] = ProviderSpec(type="fake")
    for role in cfg.models.roles.values():
        role.provider = "deneme"
    for _ in range(3):
        repo_llm.insert_call(conn, task="triage", role="hizli", provider="deneme", model="gemini-3.5-flash-lite",
                             status="ok", input_tokens=400_000, output_tokens=20_000)
    repo_llm.insert_call(conn, task="brief", role="kaliteli", provider="deneme", model="gemini-3.8-flash",
                         status="ok", input_tokens=10_000, output_tokens=2_000)
    repo_llm.insert_call(conn, task="brief", role="hizli", provider=registry.FAKE_PROVIDER, model="sahte",
                         status="ok", input_tokens=999, output_tokens=999)          # sahte satır sayılmaz
    await commands.dispatch(ctx, "maliyet")
    text = _last(messenger)
    summary = usage.month_summary(conn, cfg)
    assert text.startswith("<b>Maliyet · Ekim 2026</b>")
    # hizli: 1,2M × 0,30 + 60K × 2,50 = 0,36 + 0,15 = 0,51 dolar
    assert "• hizli (gemini-3.5-flash-lite): 3 istek, 1.200.000 girdi ve 60.000 çıktı token'ı · liste $0,51 (25,04 TL)" in text
    assert f"Liste fiyatı karşılığı: ${render.num(summary.list_usd, 2)} ({render.num(summary.list_tl, 2)} TL)" in text
    assert "Fiilen ödenen: 0,00 TL (bütçe 300 TL)" in text
    assert "İstek: 4 / 250" in text and "Girdi token'ı: 1.210.000 / 800.000" in text and "Çıktı token'ı: 62.000 / 80.000" in text
    total = conn.execute("SELECT COUNT(*) FROM llm_calls WHERE provider != 'fake'").fetchone()[0]
    assert total == 4 == sum(r.requests for r in summary.roles)


def test_number_format():
    assert render.num(1234567) == "1.234.567" and render.num(0.5, 2) == "0,50" and render.num(1234.5, 2) == "1.234,50"
