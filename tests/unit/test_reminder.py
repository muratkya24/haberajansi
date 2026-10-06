"""Akşam hatırlatması: sahte saatle (adım 7.3)."""
from datetime import timedelta

import pytest

from haberajansi import prefs, timeutil
from haberajansi.bot import commands, render
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_state, repo_stories
from haberajansi.scheduler import jobs
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item
from tests.unit.test_scheduler import at, make, owner, runs  # noqa: F401


@pytest.fixture
def scheduler(conn, cfg, messenger, owner, runs):  # noqa: F811
    sync_sources(conn, cfg.sources)
    return make(conn, cfg, messenger)


def _sent_bulletin(conn, must=3):
    now = timeutil.now()
    bulletin = repo_bulletins.create(conn, kind="daily", period_key=timeutil.local_date().isoformat(), dry_run=False,
                                     window_start=timeutil.iso(now - timedelta(days=1)), window_end=timeutil.iso(now))
    stories = []
    for n in range(must + 2):
        item = add_item(conn, "simonwillison", f"Haber {bulletin.id}-{n}")
        stories.append(repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone()))
    repo_bulletins.replace_entries(conn, bulletin.id, {"must": stories[:must], "skim": stories[must:]})
    repo_bulletins.set_stage(conn, bulletin, "sent")
    return stories[:must]


def _reminders(messenger):
    return [m.text for m in messenger.sent if "seni bekliyor" in m.text]


async def test_off_by_default_sends_nothing(scheduler, conn, cfg, clock, messenger):
    at(clock, 5, 9)
    _sent_bulletin(conn)
    at(clock, 5, 23)
    await scheduler.tick()
    assert prefs.reminder_time(conn, cfg) is None and _reminders(messenger) == []


async def test_sent_once_when_unread_exists(scheduler, conn, cfg, clock, messenger):
    at(clock, 5, 9)
    must = _sent_bulletin(conn)
    repo_state.toggle_read(conn, must[0])
    prefs.set_reminder_time(conn, "20:30")
    at(clock, 5, 20, 29)
    await scheduler.tick()
    assert _reminders(messenger) == []                              # saatinden önce gönderilmez
    at(clock, 5, 20, 31)
    await scheduler.tick()
    assert _reminders(messenger) == ["Bugünün 3 haberinden 2'si seni bekliyor."]
    at(clock, 5, 22)
    await scheduler.tick()
    assert len(_reminders(messenger)) == 1                          # günde ikinci kez gönderilmez
    events = conn.execute("SELECT data FROM events WHERE type='reminder_sent'").fetchall()
    assert [e[0] for e in events] == ['{"unread": 2, "total": 3}']
    at(clock, 6, 9)                                                 # ertesi gün yeni bülten, yeni hatırlatma
    _sent_bulletin(conn, must=1)
    at(clock, 6, 21)
    await scheduler.tick()
    assert _reminders(messenger)[-1] == "Bugünün 1 haberi seni bekliyor." and len(_reminders(messenger)) == 2


async def test_not_sent_when_all_read_or_no_bulletin(scheduler, conn, clock, messenger):
    prefs.set_reminder_time(conn, "20:30")
    prefs.set_paused(conn, True)                                    # otomatik bülten başlamasın
    at(clock, 5, 21)
    await scheduler.tick()
    assert _reminders(messenger) == []                              # bugün bülten yok
    for story in _sent_bulletin(conn):
        repo_state.toggle_read(conn, story)
    await scheduler.tick()
    assert _reminders(messenger) == [] and jobs.reminder_due(conn, scheduler.cfg) is None


async def test_failed_send_is_retried_next_tick(scheduler, conn, clock, messenger):
    at(clock, 5, 9)
    _sent_bulletin(conn)
    prefs.set_reminder_time(conn, "20:30")
    at(clock, 5, 21)
    messenger.fail_on_send = {1}
    await scheduler.tick()
    assert _reminders(messenger) == []
    await scheduler.tick()
    assert len(_reminders(messenger)) == 1


async def test_command_turns_on_and_off(conn, cfg, clock, messenger):
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    await commands.dispatch(ctx, "hatirlatma")
    assert "kapalı" in messenger.sent[-1].text
    await commands.dispatch(ctx, "hatirlatma", "8:5")
    assert prefs.reminder_time(conn, cfg) == "08:05" and "08:05" in messenger.sent[-1].text
    await commands.dispatch(ctx, "hatirlatma", "akşam")
    assert messenger.sent[-1].text == render.reminder_invalid() and prefs.reminder_time(conn, cfg) == "08:05"
    await commands.dispatch(ctx, "hatirlatma", "kapat")
    assert prefs.reminder_time(conn, cfg) is None and messenger.sent[-1].text == render.reminder_off()


def test_reminder_wording():
    assert render.reminder(3, 3) == "Bugünün 3 haberi seni bekliyor."
    assert [render.reminder(n, 12) for n in (1, 3, 6, 9, 10)] == [
        "Bugünün 12 haberinden 1'i seni bekliyor.", "Bugünün 12 haberinden 3'ü seni bekliyor.",
        "Bugünün 12 haberinden 6'sı seni bekliyor.", "Bugünün 12 haberinden 9'u seni bekliyor.",
        "Bugünün 12 haberinden 10'u seni bekliyor."]
