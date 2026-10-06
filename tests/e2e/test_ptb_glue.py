"""PTB uygulaması sahte Bot API sunucusuna bağlanır: /start, /yardim ve bir düğme basışı uçtan uca işlenir."""
import asyncio
import json

import pytest

from haberajansi.bot import guard, keyboards, pairing
from haberajansi.bot.app import TelegramBot
from haberajansi.bot.messenger import keyboard_to_json
from haberajansi.db import repo_state, repo_stories
from haberajansi.sources.sync import sync_sources
from tests.fake_botapi import TOKEN, FakeBotAPI
from tests.helpers import add_item

pytestmark = pytest.mark.e2e
CHAT = 777001


@pytest.fixture
def api():
    server = FakeBotAPI().start()
    yield server
    server.stop()


async def _wait_for(condition, timeout=10.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not condition():
        if loop.time() > deadline:
            raise AssertionError("beklenen çağrılar gelmedi")
        await asyncio.sleep(0.02)


async def test_start_help_and_button_press(api, conn, cfg):
    sync_sources(conn, cfg.sources)
    item = add_item(conn, "simonwillison", "Yeni model")
    story = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone())
    keyboard = keyboards.must_keyboard(story, "https://ornek.dev/x")
    pairing.open_window(conn, 10)

    api.push_message(CHAT, "/start", name="Murat <K>")
    api.push_message(CHAT, "/yardim")
    api.push_callback(CHAT, f"r:{story}", message_id=321, keyboard=json.loads(keyboard_to_json(keyboard)))
    api.push_message(999, "/yardim")                                  # sahip olmayan sohbet

    bot = TelegramBot(conn, cfg, TOKEN, base_url=api.base_url)
    await bot.start()
    try:
        await _wait_for(lambda: "editMessageReplyMarkup" in api.methods() and "answerCallbackQuery" in api.methods())
        await asyncio.sleep(0.3)                                       # yabancının mesajı da işlenmiş olsun
    finally:
        await bot.stop()

    assert api.tokens == {TOKEN}
    methods = api.methods()
    assert methods[0] == "getMe" and "setMyCommands" in methods and "deleteWebhook" in methods
    names = [c["command"] for c in api.calls_of("setMyCommands")[0]["commands"]]
    assert names[:3] == ["start", "yardim", "bugun"] and "maliyet" in names

    sends = api.calls_of("sendMessage")
    assert [int(s["chat_id"]) for s in sends] == [CHAT, CHAT]           # yabancıya yanıt gitmedi
    assert "Merhaba Murat &lt;K&gt;, eşleştik" in sends[0]["text"] and sends[1]["text"].startswith("<b>Komutlar</b>")
    assert all(s["parse_mode"] == "HTML" and s["link_preview_options"]["is_disabled"] is True for s in sends)
    assert guard.owner_chat_id(conn) == CHAT and guard.owner_name(conn) == "Murat <K>"

    (answer,) = api.calls_of("answerCallbackQuery")
    assert answer["text"] == "Okundu"
    (edit,) = api.calls_of("editMessageReplyMarkup")
    assert int(edit["chat_id"]) == CHAT and int(edit["message_id"]) == 321
    rows = edit["reply_markup"]["inline_keyboard"]
    assert rows[0][0] == {"text": "Aç ↗", "url": "https://ornek.dev/x"}
    assert [b["text"] for b in rows[1]] == ["Okundu ✓", "👍", "👎"] and rows[1][0]["callback_data"] == f"r:{story}"
    assert repo_state.read_ids(conn, [story]) == {story}


async def test_send_and_edit_through_messenger(api, conn, cfg):
    pairing.open_window(conn, 10)
    pairing.try_pair(conn, CHAT, "Murat")
    bot = TelegramBot(conn, cfg, TOKEN, base_url=api.base_url)
    await bot.app.initialize()
    try:
        messenger = bot.messenger()
        first = await messenger.send("<b>bir</b>", keyboards.resend_keyboard(5))
        second = await messenger.send("iki", reply_to=first)
        await messenger.edit_text(first, "bir (düzenlendi)", None)
        await messenger.edit_keyboard(second, keyboards.try_keyboard(9))
    finally:
        await bot.app.shutdown()
    assert second == first + 1
    sends = api.calls_of("sendMessage")
    assert sends[0]["reply_markup"]["inline_keyboard"][0][0] == {"text": "Yeniden gönder", "callback_data": "resend:5"}
    assert sends[1]["reply_parameters"]["message_id"] == first
    assert api.calls_of("editMessageText")[0]["text"] == "bir (düzenlendi)"
    assert api.calls_of("editMessageReplyMarkup")[0]["reply_markup"]["inline_keyboard"][0][1]["callback_data"] == "t:9:s"
