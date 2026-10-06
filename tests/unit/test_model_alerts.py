"""Model uyarıları: sahte model (sınırlı kipte) ve sahte Messenger ile (adım 5.7)."""
from datetime import timedelta

import pytest

from haberajansi import timeutil
from haberajansi.bot import alerts, commands, render
from haberajansi.bot.context import BotContext
from haberajansi.config import ProviderSpec
from haberajansi.db import repo_bulletins, repo_llm
from haberajansi.llm import health, registry, usage
from haberajansi.llm.base import AuthError, LLMError, RateLimited, Transient
from haberajansi.llm.runner import run_task
from haberajansi.pipeline import compose
from haberajansi.pipeline import run as run_mod
from haberajansi.pipeline.run import run_daily
from haberajansi.tools import preview

COMMUNITY = {"baslik": "Yeni model", "platform": "Hacker News", "yorum_sayisi": 12, "yorumlar": "iyi"}
SECRET = "AIza-cok-gizli-anahtar-123"


@pytest.fixture
def limited(cfg, conn, clock):
    """Sahte kip kapalı: roller 'deneme' adlı sahte türde sağlayıcıyı kullanır, satırlar gerçek sayılır."""
    cfg.models.providers["deneme"] = ProviderSpec(type="fake", api_key_env="DENEME_API_KEY")
    for role in cfg.models.roles.values():
        role.provider, role.rpm = "deneme", 6000
    return registry.fake_client()


def _bulletin(conn, *, dry_run=False, stage="sent", **stats):
    bulletin = repo_bulletins.create(conn, kind="daily", period_key=timeutil.local_date().isoformat(), dry_run=dry_run,
                                     window_start=timeutil.iso(timeutil.now() - timedelta(days=1)),
                                     window_end=timeutil.iso())
    repo_bulletins.update_stats(conn, bulletin, items_scanned=10, stories=5, **stats)
    repo_bulletins.set_stage(conn, bulletin, stage)
    return bulletin


def _alert_events(conn):
    return [r["data"] for r in conn.execute("SELECT data FROM events WHERE type='model_alert' ORDER BY id")]


async def test_fallback_gives_header_note_only(limited, cfg, conn, messenger):
    bulletin = _bulletin(conn)
    for _ in range(2):
        limited.script("community", LLMError("sunucu hatası"))
        await run_task(conn, "community", COMMUNITY, bulletin_id=bulletin.id, cfg=cfg)
    state = health.bulletin_health(conn, bulletin.id)
    assert state.fallbacks == {"gemini-3.5-flash": 2} and not state.unanswered and not state.quota_models
    assert compose.notices(conn, bulletin) == ["Bugün 2 iş yedek modelle yapıldı (gemini-3.5-flash)."]
    assert "<i>Not: Bugün 2 iş yedek modelle yapıldı (gemini-3.5-flash).</i>" in compose.build_messages(conn, cfg, bulletin)[0]["body"]
    assert await alerts.send_due(conn, cfg, messenger, bulletin) == [] and messenger.sent == []


async def test_daily_quota_alert_once_per_day(limited, cfg, conn, messenger, clock):
    bulletin = _bulletin(conn)
    clock.advance(minutes=44)                                              # 09:14 İstanbul
    limited.script("community", RateLimited("kota", daily=True))
    await run_task(conn, "community", COMMUNITY, bulletin_id=bulletin.id, cfg=cfg)
    sent = await alerts.send_due(conn, cfg, messenger, bulletin)
    assert [a.kind for a in sent] == ["quota"]
    assert messenger.sent[0].text == ("gemini-3.8-flash günlük kotası 09:14'te doldu (bugün 1 çağrı). "
                                      "Kalan işler gemini-3.5-flash ile sürüyor.")
    assert "gemini-3.8-flash günlük kotası doldu, bugün kısa." in compose.notices(conn, bulletin)
    await run_task(conn, "community", COMMUNITY, cfg=cfg)                   # aynı gün: yedekle sürer
    assert await alerts.send_due(conn, cfg, messenger, bulletin) == [] and len(messenger.sent) == 1
    clock.advance(days=1)
    limited.script("community", RateLimited("kota", daily=True))
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [a.kind for a in await alerts.send_due(conn, cfg, messenger)] == ["quota"]      # ertesi gün yeniden
    assert len(messenger.sent) == 2 and len(_alert_events(conn)) == 2


async def test_rpd_limit_counts_as_quota_and_no_fallback_left(limited, cfg, conn, messenger, clock):
    for name in ("kaliteli", "yedek", "hizli"):
        cfg.models.roles[name].rpd = 1
    for _ in range(3):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
        clock.advance(seconds=5)
    hits = health.quota_today(conn, cfg)
    assert [(h.model, h.calls) for h in hits] == [("gemini-3.8-flash", 1), ("gemini-3.5-flash", 1), ("gemini-3.5-flash-lite", 1)]
    assert hits[0].fallback_model is None                                   # yedeklerin hepsi dolu
    sent = await alerts.send_due(conn, cfg, messenger)
    assert [a.key for a in sent] == ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]
    assert messenger.sent[0].text.endswith("Bugün kalan özetler yazılamayacak.")
    assert "Kalan işler gemini-3.1-flash-lite ile sürüyor." in messenger.sent[2].text


async def test_chain_failure_alert_and_header_note(limited, cfg, conn, messenger):
    bulletin = _bulletin(conn)
    for _ in range(2):                                                      # iki ayrı görev de yanıtsız kalır
        for _ in range(3):
            limited.script("community", LLMError("sunucu <500> hatası"))
        with pytest.raises(LLMError):
            await run_task(conn, "community", COMMUNITY, bulletin_id=bulletin.id, cfg=cfg)
    assert compose.notices(conn, bulletin) == ["Topluluk özeti yazılamadı: modeller yanıt vermedi."]
    sent = await alerts.send_due(conn, cfg, messenger, bulletin)
    assert [a.kind for a in sent] == ["chain"]
    assert messenger.sent[0].text == ("Topluluk özeti hazırlanamadı: kaliteli ve yedekleri yanıt vermedi "
                                      "(sunucu &lt;500&gt; hatası). Ayrıntı için /durum.")
    assert await alerts.send_due(conn, cfg, messenger, bulletin) == []      # günde bir


async def test_raw_bulletin_alert_replaces_chain_alert(limited, cfg, conn, messenger):
    bulletin = _bulletin(conn, model_unavailable="model yanıt vermedi")
    for _ in range(3):
        limited.script("triage", Transient("503"))
        limited.script("triage", Transient("503"))
    with pytest.raises(LLMError):
        await run_task(conn, "triage", {"profil": "p", "etiket_sozlugu": "-", "adaylar_json": "[]"},
                       bulletin_id=bulletin.id, cfg=cfg)
    sent = await alerts.send_due(conn, cfg, messenger, bulletin)
    assert [a.kind for a in sent] == ["raw"]
    assert messenger.sent[0].text == ("Bugün dil modeline ulaşamadım (model yanıt vermedi), bülten özetsiz gitti. "
                                      "Ayrıntı için /durum.")
    assert compose.notices(conn, bulletin) == []                            # ham bültenin kendi açıklaması var


async def test_auth_error_alert_never_contains_key(limited, cfg, conn, messenger, monkeypatch):
    monkeypatch.setenv("DENEME_API_KEY", SECRET)
    limited.script("community", AuthError(f"anahtar geçersiz: {SECRET}"))
    with pytest.raises(AuthError):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    sent = await alerts.send_due(conn, cfg, messenger)
    assert [(a.kind, a.key) for a in sent] == [("auth", "deneme")]
    assert messenger.sent[0].text == "deneme anahtarı kabul edilmedi. .env dosyasındaki DENEME_API_KEY değerini denetle."
    assert SECRET not in messenger.sent[0].text and all(SECRET not in e for e in _alert_events(conn))
    assert await alerts.send_due(conn, cfg, messenger) == []


async def test_missing_key_alert(cfg, conn, clock, messenger):
    with pytest.raises(AuthError):                                          # gerçek Gemini rolü, anahtar yok
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    row = conn.execute("SELECT * FROM llm_calls").fetchone()
    assert (row["status"], row["provider"]) == ("failed", "gemini") and row["error"].startswith("AuthError:")
    await alerts.send_due(conn, cfg, messenger)
    assert messenger.sent[0].text == "gemini anahtarı yok. .env dosyasına GEMINI_API_KEY değerini kendin yaz."


async def test_upgrade_hint_after_three_quota_days(limited, cfg, conn, messenger, clock):
    clock.advance(days=-4)
    for day in range(5):                                                     # 5 günün 3'ünde kota dolar
        if day in (0, 2, 4):
            limited.script("community", RateLimited("kota", daily=True))
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
        if day < 4:
            assert "upgrade" not in [a.kind for a in alerts.due(conn, cfg)]
            clock.advance(days=1)
    kinds = [a.kind for a in await alerts.send_due(conn, cfg, messenger)]
    assert kinds == ["quota", "upgrade"]
    estimate = health.upgrade_estimate_tl(conn, cfg)
    days_elapsed = (timeutil.now() - timeutil.month_start()).total_seconds() / 86400
    assert estimate == pytest.approx(usage.month_summary(conn, cfg).list_tl / days_elapsed * 30) and estimate > 0
    assert messenger.sent[-1].text == (
        "Son 7 günün 3'ünde ücretsiz kota doldu (gemini-3.8-flash). Ücretli plana geçersen bu kullanım liste "
        f"fiyatıyla ayda yaklaşık {render.num(estimate)} TL eder (bütçe 300 TL). Ayrıntı için /maliyet.")
    clock.advance(hours=3)
    assert [a.kind for a in await alerts.send_due(conn, cfg, messenger)] == []     # öneri haftada bir
    clock.advance(days=7)
    assert "upgrade" not in [a.kind for a in alerts.due(conn, cfg)]                 # pencere boşaldı


async def test_dry_run_sends_nothing_but_preview_lists(limited, cfg, conn, messenger):
    bulletin = _bulletin(conn, dry_run=True, stage="composed")
    limited.script("community", RateLimited("kota", daily=True))
    await run_task(conn, "community", COMMUNITY, bulletin_id=bulletin.id, cfg=cfg)
    assert await alerts.send_due(conn, cfg, messenger, bulletin) == [] and messenger.sent == []
    assert _alert_events(conn) == []
    page = preview.render_preview(conn, bulletin)
    assert "Gönderilecek model uyarıları (1)" in page and "gemini-3.8-flash günlük kotası" in page


async def test_fake_provider_rows_are_ignored(fake_llm, cfg, conn, clock, messenger):
    bulletin = _bulletin(conn)
    for _ in range(3):
        fake_llm.script("community", RateLimited("kota", daily=True))
    with pytest.raises(LLMError):
        await run_task(conn, "community", COMMUNITY, bulletin_id=bulletin.id, cfg=cfg)
    assert conn.execute("SELECT COUNT(*) FROM llm_calls WHERE provider='fake'").fetchone()[0] == 4
    assert health.quota_today(conn, cfg) == [] and health.unanswered_today(conn) == []
    assert compose.notices(conn, bulletin) == [] and alerts.due(conn, cfg, bulletin) == []
    assert "Gönderilecek model uyarıları" not in preview.render_preview(conn, bulletin)


async def test_pipeline_sends_alerts_after_run(limited, cfg, conn, messenger, monkeypatch):
    async def enrich(ctx):
        if not health.quota_today(conn, cfg):
            limited.script("community", RateLimited("kota", daily=True))
        await run_task(conn, "community", COMMUNITY, bulletin_id=ctx.bulletin.id, cfg=cfg)
        repo_bulletins.replace_messages(conn, ctx.bulletin.id, [{"section": "header", "body": "başlık"}])

    monkeypatch.setattr(run_mod, "STEPS", [("composed", enrich)])
    dry = await run_daily(conn, cfg, dry_run=True, messenger=messenger)
    assert dry.stage == "composed" and messenger.sent == []                  # kuru çalıştırmada uyarı gitmez
    real = await run_daily(conn, cfg, messenger=messenger)
    assert real.stage == "sent"
    assert [m.text[:8] for m in messenger.sent] == ["başlık", "gemini-3"]    # önce bülten, sonra uyarı


async def test_status_and_cost_show_week_health(limited, cfg, conn, messenger, clock):
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    await commands.dispatch(ctx, "durum")
    assert "Bu sürede gerçek model çağrısı yok." in messenger.sent[-1].text
    limited.script("community", Transient("503"))
    await run_task(conn, "community", COMMUNITY, cfg=cfg)                    # 1 geçici, 1 ok
    limited.script("community", RateLimited("kota", daily=True))
    await run_task(conn, "community", COMMUNITY, cfg=cfg)                    # kota, yedekle ok
    for _ in range(2):
        limited.script("community", LLMError("x"))
    with pytest.raises(LLMError):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)                # yedek ve hizli düşer: yanıtsız
    week = {r.role: r for r in health.week_summary(conn, cfg)}
    assert vars(week["kaliteli"]) == {"role": "kaliteli", "model": "gemini-3.8-flash", "calls": 3, "fallbacks": 1,
                                      "transient": 1, "quota_days": 1, "unanswered": 1}
    assert week["yedek"].calls == 2 and week["hizli"].calls == 1
    await commands.dispatch(ctx, "durum")
    text = messenger.sent[-1].text
    assert "<b>Model sağlığı (son 7 gün)</b>" in text
    assert ("• kaliteli (gemini-3.8-flash): 3 çağrı, 1 iş yedek modele düştü, 1 geçici hata, kota 1 gün doldu, "
            "1 görev yanıtsız kaldı") in text
    await commands.dispatch(ctx, "maliyet")
    text = messenger.sent[-1].text
    assert "<b>Model sağlığı (son 7 gün)</b>" in text and "Ücretli plana geçersen bu ayın kullanımı" in text
    total = conn.execute("SELECT COUNT(*) FROM llm_calls WHERE status NOT IN ('budget','failed')").fetchone()[0]
    assert sum(r.calls for r in week.values()) == total == 6
    clock.advance(days=8)
    assert all(r.calls == 0 for r in health.week_summary(conn, cfg))


def test_time_suffix_and_notes():
    at = timeutil.to_local(timeutil.now()).replace
    spoken = {(8, 0): "08:00'de", (8, 14): "08:14'te", (9, 30): "09:30'da", (10, 0): "10:00'da", (13, 6): "13:06'da",
              (20, 40): "20:40'ta", (7, 59): "07:59'da", (23, 7): "23:07'de", (16, 0): "16:00'da", (9, 20): "09:20'de"}
    for (hour, minute), expected in spoken.items():
        assert render.at_time(at(hour=hour, minute=minute)) == expected
    assert render.model_notes({}, [], []) == []
    assert render.model_notes({"a": 1, "b": 2}, ["m"], ["brief", "brief", "video"]) == [
        "Bugün 3 iş yedek modelle yapıldı (a, b).", "Ayrıntılı özet yazılamadı: modeller yanıt vermedi.",
        "Video özeti yazılamadı: modeller yanıt vermedi.", "m günlük kotası doldu, bugün kısa."]
    assert "5'inde" in render.alert_upgrade(5, 7, ["m"], 180, 300) and "6'sında" in render.alert_upgrade(6, 7, ["m"], 1, 300)
    assert repo_llm.NOT_CALLS == ("budget", "failed")


async def test_budget_warning_once_a_month(limited, cfg, conn, messenger, clock):
    """Fiilen ödenen tutar bütçenin yüzde 80'ini geçince tek mesaj; ücretsiz katmanda hiç gitmez."""
    role = cfg.models.roles["kaliteli"]
    repo_llm.insert_call(conn, task="brief", role="kaliteli", provider=role.provider, model=role.model, status="ok",
                         input_tokens=5_000_000, output_tokens=500_000)
    assert await alerts.send_due(conn, cfg, messenger) == []            # free_tier: ödenen 0 TL
    role.free_tier = False
    cfg.models.limits.monthly_budget_tl = 300
    paid = usage.month_summary(conn, cfg).paid_tl
    assert paid >= 240
    sent = await alerts.send_due(conn, cfg, messenger)
    assert [a.kind for a in sent] == ["budget"]
    assert messenger.sent[-1].text == f"Bu ay model kullanımı {render.num(paid)} TL'ye ulaştı (bütçe 300 TL)."
    clock.advance(days=3)
    assert await alerts.send_due(conn, cfg, messenger) == []            # aynı ay içinde yinelenmez


def test_backup_only_model_quota_says_work_continues(cfg, conn, clock):
    # Hiçbir görevin asıl rolü olmayan yedek modelin kotası dolunca "özetler yazılamayacak" denmez.
    repo_llm.insert_call(conn, task="brief", role="yedek", provider="gemini", model="gemini-3.5-flash",
                         status="quota_day", attempt=1, error="kota")
    hit = health.quota_today(conn, cfg)[0]
    assert hit.model == "gemini-3.5-flash" and hit.backup_only
    text = alerts.candidates(conn, cfg)[0].text
    assert text.endswith("Bu model yalnızca yedek; işler asıl modellerle sürüyor.")


def test_role_model_change_keeps_old_model_rows_apart(cfg, conn, clock):
    # Rolün modeli değişince eski modelin hataları yeni modelin satırına yazılmaz; fiyatı da modelden bulunur.
    call = dict(task="brief", provider="gemini", attempt=1)
    repo_llm.insert_call(conn, role="hizli", model="gemini-3.8-flash", status="transient", error="503", **call)
    repo_llm.insert_call(conn, role="hizli", model="gemini-3.8-flash", status="ok",
                         input_tokens=1_000_000, output_tokens=0, **call)
    repo_llm.insert_call(conn, role="hizli", model="gemini-3.5-flash-lite", status="ok",
                         input_tokens=1_000_000, output_tokens=0, **call)
    rows = {(r.role, r.model): r for r in health.week_summary(conn, cfg)}
    assert (rows["hizli", "gemini-3.5-flash-lite"].calls, rows["hizli", "gemini-3.5-flash-lite"].transient) == (1, 0)
    assert (rows["hizli", "gemini-3.8-flash"].calls, rows["hizli", "gemini-3.8-flash"].transient) == (2, 1)
    costs = {(r.role, r.model): r.list_usd for r in usage.month_summary(conn, cfg).roles}
    assert costs["hizli", "gemini-3.8-flash"] == pytest.approx(0.75)        # kaliteli rolünün fiyatıyla
    assert costs["hizli", "gemini-3.5-flash-lite"] == pytest.approx(0.30)
