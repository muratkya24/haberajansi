import pytest

from haberajansi.bot import outbox
from haberajansi.bot.messenger import Button, keyboard_to_json
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.pipeline import run as run_mod
from haberajansi.pipeline.run import run_daily
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx


def _story(conn, n):
    item = add_item(conn, "simonwillison", f"Haber {n}")
    story = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone())
    repo_stories.save_score(conn, story, 3.0, 9.0, {"sources": 1})
    return story


@pytest.fixture
def ready(conn, cfg, clock, messenger):
    """Bileşimi bitmiş, beş mesajlı bir bülten."""
    sync_sources(conn, cfg.sources)
    ctx = make_ctx(conn, cfg, clock, messenger=messenger)
    stories = [_story(conn, n) for n in range(3)]
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": stories[:1], "skim": stories[1:2], "rest": stories[2:]})
    keyboard = keyboard_to_json([[Button("Okudum", callback_data=f"r:{stories[0]}")]])
    repo_bulletins.replace_messages(conn, ctx.bulletin.id, [
        {"section": "header", "body": "başlık"}, {"section": "must", "body": "bir", "keyboard": keyboard, "ref_id": stories[0],
                                                  "preview_url": "https://ornek.dev/bir"},
        {"section": "skim", "body": "göz at"}, {"section": "tools", "body": "araçlar"}, {"section": "closing", "body": "kapanış"}])
    repo_bulletins.set_stage(conn, ctx.bulletin, "composed")
    return ctx, stories


async def test_messages_go_in_order_with_interval(ready, conn, cfg, messenger, clock):
    ctx, stories = ready
    await outbox.deliver(conn, cfg, ctx.bulletin, messenger)
    assert [m.text for m in messenger.sent] == ["başlık", "bir", "göz at", "araçlar", "kapanış"]
    assert clock.sleeps == [1.0] * 4
    assert messenger.sent[1].keyboard[0][0].callback_data == f"r:{stories[0]}"
    # Görsel önizleme yalnızca adresi verilen mesajda istenir.
    assert [m.preview_url for m in messenger.sent] == [None, "https://ornek.dev/bir", None, None, None]
    rows = repo_bulletins.messages(conn, ctx.bulletin.id)
    assert [r["message_id"] for r in rows] == [m.message_id for m in messenger.sent] and all(r["sent_at"] for r in rows)
    assert ctx.bulletin.sent_at and ctx.bulletin.stats["messages_sent"] == 5
    tiers = [repo_stories.get(conn, s)["delivered_tier"] for s in stories]
    assert tiers == ["must", "skim", "rest"]
    event = conn.execute("SELECT * FROM events WHERE type='bulletin_sent'").fetchone()
    assert event["ref_id"] == ctx.bulletin.id and repo_bulletins.message_by_telegram_id(conn, rows[1]["message_id"])["section"] == "must"


async def test_failure_resumes_with_remaining_only(ready, conn, cfg, messenger, clock, monkeypatch):
    ctx, stories = ready
    monkeypatch.setattr(run_mod, "STEPS", [])
    messenger.fail_on_send = {3}
    bulletin = await run_daily(conn, cfg, messenger=messenger)
    assert bulletin.id == ctx.bulletin.id and bulletin.stage == "sending" and "ConnectionError" in bulletin.error
    assert [m.text for m in messenger.sent] == ["başlık", "bir"]
    assert repo_stories.get(conn, stories[0])["delivered_tier"] is None        # yarım gönderimde teslim işlenmez
    assert len(repo_bulletins.pending_messages(conn, bulletin.id)) == 3
    bulletin = await run_daily(conn, cfg, messenger=messenger)
    assert bulletin.stage == "sent" and bulletin.finished_at and bulletin.error is None
    assert [m.text for m in messenger.sent] == ["başlık", "bir", "göz at", "araçlar", "kapanış"]   # hiçbiri iki kez gitmez
    assert repo_stories.get(conn, stories[0])["delivered_tier"] == "must"
    await run_daily(conn, cfg, messenger=messenger)                              # gönderilmiş bülten yeniden gitmez
    assert len(messenger.sent) == 5
    assert conn.execute("SELECT COUNT(*) FROM events WHERE type='bulletin_sent'").fetchone()[0] == 1


async def test_dry_run_never_sends_or_marks_delivered(conn, cfg, clock, messenger, monkeypatch):
    sync_sources(conn, cfg.sources)
    story = _story(conn, 1)

    async def compose(ctx):
        repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": [story]})
        repo_bulletins.replace_messages(conn, ctx.bulletin.id, [{"section": "header", "body": "başlık"}])

    monkeypatch.setattr(run_mod, "STEPS", [("composed", compose)])
    dry = await run_daily(conn, cfg, dry_run=True, messenger=messenger)
    assert dry.stage == "composed" and messenger.sent == [] and dry.sent_at is None
    assert repo_stories.get(conn, story)["delivered_tier"] is None
    with pytest.raises(RuntimeError):
        await outbox.deliver(conn, cfg, dry, messenger)
    real = await run_daily(conn, cfg, messenger=messenger)                       # kuru çalıştırma gerçeği engellemez
    assert real.stage == "sent" and len(messenger.sent) == 1


async def test_missing_messenger_keeps_stage(ready, conn, cfg, monkeypatch):
    ctx, _ = ready
    monkeypatch.setattr(run_mod, "STEPS", [])
    bulletin = await run_daily(conn, cfg)
    assert bulletin.stage == "sending" and "Telegram bağlantısı yok" in bulletin.error
