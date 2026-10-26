"""Bozulma modları: docs/01 D3 tablosunun her satırı için bülten içeriği (adım 14.1).

Hat kayıtlı akışlarla baştan sona çalışır. Model, sayılan (sınırlı) sahte sağlayıcıdır.
"""
import pytest

from haberajansi.bot import render
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm import usage
from haberajansi.llm.base import LLMError, RateLimited, Transient
from haberajansi.pipeline import run as run_mod
from haberajansi.pipeline.run import run_daily
from haberajansi.sources.sync import sync_sources
from tests.unit.test_model_alerts import limited  # noqa: F401
from tests.unit.test_pipeline_compose import recorded_http
from tests.unit.test_scheduler import owner  # noqa: F401


@pytest.fixture
def world(conn, cfg, clock, owner, messenger):  # noqa: F811
    sync_sources(conn, cfg.sources)
    return conn


async def run(conn, cfg, messenger, **kwargs):
    async with recorded_http(cfg) as http:
        return await run_daily(conn, cfg, messenger=messenger, http=http, **kwargs)


def bodies(conn, bulletin, section):
    return [m["body"] for m in repo_bulletins.messages(conn, bulletin.id) if m["section"] == section]


def before_enrich(monkeypatch, hook):
    """Zenginleştirme adımından hemen önce çalışacak kanca (o ana kadarki model kullanımı bilinsin diye)."""
    steps = []
    for stage, step in run_mod.STEPS:
        if stage == "enriched":
            async def wrapped(ctx, step=step):
                hook(ctx)
                await step(ctx)
            steps.append((stage, wrapped))
        else:
            steps.append((stage, step))
    monkeypatch.setattr(run_mod, "STEPS", steps)


async def test_no_model_gives_raw_bulletin(world, cfg, clock, messenger):
    """Satır 1: anahtar yok. Başlıklar popülerliğe göre, özetsiz; en üstte açıklama; ayrıca ham bülten ve anahtar uyarısı."""
    bulletin = await run(world, cfg, messenger)
    assert bulletin.stage == "sent" and "GEMINI_API_KEY" in bulletin.stats["model_unavailable"]
    raw, closing, *alerts = messenger.sent
    lines = raw.text.splitlines()
    assert lines[0] == "☀️ <b>Günaydın!</b>" and lines[1] == "<i>5 Ekim Pazartesi</i>"
    assert lines[2].startswith("⚠️ <i>Dil modeli şu an kullanılamıyor (") and "özetsiz, başlıklar popülerliğe göre sıralı" in lines[2]
    numbered = [line for line in lines if line[:1].isdigit()]
    assert len(numbered) == cfg.settings.bulletin.raw_count == 20 and numbered[0].startswith('1. <a href="')
    shown = repo_bulletins.entries(world, bulletin.id)["raw"]
    popularity = [repo_stories.get(world, sid)["popularity"] or 0 for sid in shown]
    assert popularity == sorted(popularity, reverse=True) and popularity[0] > 0
    assert "Neden önemli" not in raw.text and "[sahte]" not in raw.text
    assert "Tümünü göster" in closing.keyboard[0][0].text
    assert [a.text.split(" (")[0].split(". ")[0] for a in alerts] == ["Bugün dil modeline ulaşamadım", "gemini anahtarı yok"]
    everything = [sid for ids in repo_bulletins.entries(world, bulletin.id).values() for sid in ids]
    assert len(everything) == len(set(everything)) == bulletin.stats["stories"]        # hiçbir haber gizlenmedi


async def test_near_limit_skips_optional_jobs_then_briefs(world, cfg, clock, messenger, limited, monkeypatch):  # noqa: F811
    """Satır 2: günlük sınır. Önce isteğe bağlı işler atlanır ve not düşülür; sınır dolunca özetler de yazılamaz."""
    left = {"n": 3}

    def tighten(ctx):
        cfg.models.limits.daily_requests = usage.today_usage(ctx.conn).requests + left["n"]

    before_enrich(monkeypatch, tighten)
    bulletin = await run(world, cfg, messenger)
    assert bulletin.stage == "sent" and bulletin.stats["briefs"] == 3 and bulletin.stats["briefs_failed"] == 0
    assert bulletin.stats["optional_skipped"] == ["skim_refine", "community", "try", "video"]
    for task in ("skim_refine", "community", "try", "video"):
        assert limited.calls_for(task) == []
    header = messenger.sent[0].text
    assert ("<i>Not: Günlük model sınırına yaklaşıldı; şunlar atlandı: göz at iyileştirmesi, topluluk özeti, bunu dene, "
            "günün videosu.</i>") in header
    assert "sınırı doldu" not in header and len(bodies(world, bulletin, "must")) == 3
    assert all("Neden önemli?" in body for body in bodies(world, bulletin, "must"))
    assert bodies(world, bulletin, "skim") and not bodies(world, bulletin, "try") and not bodies(world, bulletin, "video")


async def test_full_limit_drops_briefs_with_note(world, cfg, clock, messenger, limited, monkeypatch):  # noqa: F811
    before_enrich(monkeypatch, lambda ctx: setattr(cfg.models.limits, "daily_requests",
                                                   usage.today_usage(ctx.conn).requests + 1))
    bulletin = await run(world, cfg, messenger)
    assert bulletin.stage == "sent" and (bulletin.stats["briefs"], bulletin.stats["briefs_failed"]) == (1, 2)
    header = messenger.sent[0].text
    assert "<i>Not: Günlük model sınırı doldu, bugün kısa.</i>" in header and "şunlar atlandı" in header
    must = bodies(world, bulletin, "must")
    assert len(must) == 3 and sum("Ayrıntılı özet yazılamadı." in body for body in must) == 2
    assert len(limited.calls_for("brief")) == 1                        # sınır dolduktan sonra model çağrılmaz


async def test_provider_quota_note_and_fallback(world, cfg, clock, messenger, limited):  # noqa: F811
    """Satır 2 ve 3: sağlayıcının günlük kotası dolar; işler yedek modelle sürer, bülten eksiksiz çıkar."""
    limited.script("brief", RateLimited("günlük kota", daily=True))
    bulletin = await run(world, cfg, messenger)
    quality, backup = cfg.models.roles["kaliteli"].model, cfg.models.roles["yedek"].model
    header = messenger.sent[0].text
    assert f"<i>Not: {quality} günlük kotası doldu, bugün kısa.</i>" in header
    assert f"iş yedek modelle yapıldı ({backup})" in header
    must = bodies(world, bulletin, "must")
    assert len(must) == 3 and all("Neden önemli?" in body for body in must) and bulletin.stats["briefs_failed"] == 0
    assert any(m.text.startswith(f"{quality} günlük kotası") for m in messenger.sent)     # ayrıca anında mesaj


async def test_fallback_is_only_a_header_note(world, cfg, clock, messenger, limited):  # noqa: F811
    """Satır 3: bir rol yanıt veremedi, yedek model kullanıldı. Bülten eksiksiz, başlıkta kaç iş olduğu yazar."""
    limited.script("brief", Transient("503"))
    limited.script("brief", Transient("503"))
    bulletin = await run(world, cfg, messenger)
    header = messenger.sent[0].text
    assert f"<i>Not: Bugün 1 iş yedek modelle yapıldı ({cfg.models.roles['yedek'].model}).</i>" in header
    assert bulletin.stats["briefs"] == 3 and all("Neden önemli?" in body for body in bodies(world, bulletin, "must"))
    sections = [m["section"] for m in repo_bulletins.messages(world, bulletin.id)]
    assert len(messenger.sent) == len(sections)                         # ayrı uyarı mesajı gitmez


async def test_chain_failure_drops_only_that_part(world, cfg, clock, messenger, limited):  # noqa: F811
    """Satır 4: zincirin tamamı yanıt veremedi. O özet atlanır, başlıkta hangisinin eksik olduğu yazar, uyarı gider."""
    for _ in range(3):                                                  # kaliteli, yedek, hizli
        limited.script("brief", LLMError("sunucu hatası"))
    bulletin = await run(world, cfg, messenger)
    header = messenger.sent[0].text
    assert "<i>Not: Ayrıntılı özet yazılamadı: modeller yanıt vermedi.</i>" in header
    must = bodies(world, bulletin, "must")
    assert len(must) == 3 and sum("Ayrıntılı özet yazılamadı." in body for body in must) == 1
    assert sum("Neden önemli?" in body for body in must) == 2 and bodies(world, bulletin, "skim")
    alerts = [m.text for m in messenger.sent if "hazırlanamadı" in m.text and "/durum" in m.text]
    assert len(alerts) == 1


async def test_missing_sources_are_counted_in_header(world, cfg, clock, messenger, fake_llm):
    """Satır 5: kaynakların bir kısmı çekilemedi. Bülten eldekiyle çıkar, başlıkta kaçının eksik olduğu yazar."""
    bulletin = await run(world, cfg, messenger)
    failed = bulletin.stats["sources_failed"]
    assert failed == 40 and bulletin.stats["sources_ok"] == 12 and bulletin.stage == "sent"
    assert f"<i>Not: {render.notice_sources_failed_now(failed)}</i>" in messenger.sent[0].text
    assert len(bodies(world, bulletin, "must")) == 3 and bulletin.stats["stories"] > 50


async def test_interrupted_send_continues_without_duplicates(world, cfg, clock, messenger, fake_llm):
    """Satır 6: gönderim yarıda kesildi. Gidenler kayıtlıdır, kalanlar sonraki denemede gider, hiçbiri iki kez gitmez."""
    messenger.fail_on_send = {4}
    bulletin = await run(world, cfg, messenger)
    assert bulletin.stage == "sending" and len(messenger.sent) == 3
    assert world.execute("SELECT COUNT(*) FROM stories WHERE delivered_at IS NOT NULL").fetchone()[0] == 0
    calls = len(fake_llm.calls)
    again = await run(world, cfg, messenger)
    total = len(repo_bulletins.messages(world, bulletin.id))
    assert again.id == bulletin.id and again.stage == "sent" and len(messenger.sent) == total
    assert len({m.text for m in messenger.sent}) == total and len(fake_llm.calls) == calls
    ids = [m["message_id"] for m in repo_bulletins.messages(world, bulletin.id)]
    assert ids == [m.message_id for m in messenger.sent]


async def test_crash_during_preparation_resumes_without_repeating_model_calls(world, cfg, clock, messenger, fake_llm,
                                                                               monkeypatch):
    """Satır 7: süreç bülten hazırlarken kapandı. Aynı bülten kaldığı aşamadan sürer, model çağrıları yinelenmez."""
    original = dict(run_mod.STEPS)["composed"]
    state = {"crash": True}

    async def compose(ctx):
        if state["crash"]:
            raise RuntimeError("süreç kapandı")
        await original(ctx)

    monkeypatch.setattr(run_mod, "STEPS", [(stage, compose if stage == "composed" else step) for stage, step in run_mod.STEPS])
    bulletin = await run(world, cfg, messenger)
    assert bulletin.stage == "enriched" and messenger.sent == []
    calls = {task: len(fake_llm.calls_for(task)) for task in ("triage", "cluster", "digest_extract", "brief", "skim_refine")}
    assert calls["triage"] >= 3 and calls["brief"] == 3
    state["crash"] = False
    again = await run(world, cfg, messenger)
    assert again.id == bulletin.id and again.stage == "sent" and len(messenger.sent) > 5
    assert {task: len(fake_llm.calls_for(task)) for task in calls} == calls


async def test_three_crashes_send_one_error_message(world, cfg, clock, messenger, fake_llm, monkeypatch):
    """Üç kez düşen bülten için tek hata mesajı; sonraki denemeler yeni mesaj üretmez."""
    async def broken(ctx):
        raise RuntimeError("disk dolu")

    monkeypatch.setattr(run_mod, "STEPS", [(stage, broken if stage == "ranked" else step) for stage, step in run_mod.STEPS])
    for _ in range(5):
        bulletin = await run(world, cfg, messenger)
    assert bulletin.stage == "failed" and bulletin.stats["failures"] == 3
    assert [m.text for m in messenger.sent] == [
        "Bugünkü bülteni hazırlayamadım: ranked: RuntimeError: disk dolu. /bulten ile yeniden deneyebilirsin."]
