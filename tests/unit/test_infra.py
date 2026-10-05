from datetime import UTC, datetime

import pytest

from haberajansi import paths, timeutil
from haberajansi.bot.messenger import Button, keyboard_from_json, keyboard_to_json


async def test_fake_clock_and_sleep(clock):
    assert timeutil.now() == datetime(2026, 10, 5, 5, 30, tzinfo=UTC)
    clock.advance(hours=9)
    assert timeutil.now().hour == 14
    await timeutil.sleep(65)
    assert clock.sleeps == [65]
    assert timeutil.now() == datetime(2026, 10, 5, 14, 31, 5, tzinfo=UTC)


def test_project_is_isolated(project, conn):
    assert paths.root() == project
    assert paths.db_path().parent == project / "data"
    assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0


async def test_fake_messenger(messenger):
    kb = [[Button("Okudum", callback_data="r:1"), Button("Aç ↗", url="https://e.com")]]
    first = await messenger.send("bir", kb)
    second = await messenger.send("iki", reply_to=first)
    assert second == first + 1
    assert messenger.sent[1].reply_to == first
    await messenger.edit_text(first, "bir (düzenlendi)")
    await messenger.edit_keyboard(second, kb)
    await messenger.answer_callback("cb1", "Okundu")
    assert messenger.sent[0].text == "bir (düzenlendi)" and messenger.sent[0].keyboard is None
    assert messenger.sent[1].keyboard == kb
    assert messenger.answers == [("cb1", "Okundu")]


async def test_fake_messenger_can_fail(messenger):
    messenger.fail_on_send = {2}
    await messenger.send("bir")
    with pytest.raises(ConnectionError):
        await messenger.send("iki")
    await messenger.send("iki")
    assert [m.text for m in messenger.sent] == ["bir", "iki"]


def test_keyboard_json_roundtrip():
    kb = [[Button("👍", callback_data="v:12:1")], [Button("Aç ↗", url="https://e.com/a?b=1")]]
    assert keyboard_from_json(keyboard_to_json(kb)) == kb
    assert keyboard_to_json(None) is None and keyboard_from_json(None) is None


def test_button_rules():
    with pytest.raises(ValueError):
        Button("x")
    with pytest.raises(ValueError):
        Button("x", callback_data="a" * 65)
