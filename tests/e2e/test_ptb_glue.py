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
        await messenger.send("üç", preview_url="https://ornek.dev/haber")
        await messenger.edit_text(first, "bir (düzenlendi)", None)
        await messenger.edit_keyboard(second, keyboards.try_keyboard(9))
    finally:
        await bot.app.shutdown()
    assert second == first + 1
    sends = api.calls_of("sendMessage")
    assert sends[0]["reply_markup"]["inline_keyboard"][0][0] == {"text": "Yeniden gönder", "callback_data": "resend:5"}
    assert sends[1]["reply_parameters"]["message_id"] == first
    assert sends[0]["link_preview_options"] == {"is_disabled": True}           # varsayılan: önizleme kapalı
    assert sends[2]["link_preview_options"] == {"is_disabled": False, "url": "https://ornek.dev/haber",
                                                "prefer_large_media": True, "show_above_text": True}
    assert api.calls_of("editMessageText")[0]["text"] == "bir (düzenlendi)"
    assert api.calls_of("editMessageReplyMarkup")[0]["reply_markup"]["inline_keyboard"][0][1]["callback_data"] == "t:9:s"


async def test_free_text_reply_and_photo(api, conn, cfg, fake_llm, clock):
    """Düz metin arşiv sorusudur, bülten mesajına yanıt o haberin sorusudur, fotoğrafa açıklama gider (docs/05 bölüm 7)."""
    from haberajansi.bot import outbox
    from haberajansi.db import repo_bulletins
    from tests.helpers import make_ctx
    from tests.unit.test_qa_search import story as archived

    sync_sources(conn, cfg.sources)
    pairing.open_window(conn, 10)
    pairing.try_pair(conn, CHAT, "Murat")
    run_ctx = make_ctx(conn, cfg, clock)
    must = archived(conn, "New model", title_tr="Yeni model çıktı", one_liner="Bağlam penceresi büyüdü.",
                    text="Modelin bağlam penceresi büyüdü. " * 50, url="https://ornek.dev/model")
    repo_bulletins.replace_entries(conn, run_ctx.bulletin.id, {"must": [must]})
    repo_bulletins.replace_messages(conn, run_ctx.bulletin.id, [{"section": "must", "body": "bir", "ref_id": must}])
    repo_bulletins.mark_message_sent(conn, repo_bulletins.messages(conn, run_ctx.bulletin.id)[0]["id"], 4321)
    outbox.finish(conn, run_ctx.bulletin)

    question = api.push_message(CHAT, "Bağlam ne kadar?", reply_to=4321)
    api.push_message(CHAT, None, photo=True)
    free = api.push_message(CHAT, "kuantum hata düzeltme")
    asked = api.push_message(CHAT, "/sor bağlam penceresi")
    api.push_message(999, "bağlam penceresi")                          # sahip olmayan sohbet yanıtsız kalır

    bot = TelegramBot(conn, cfg, TOKEN, base_url=api.base_url)
    await bot.start()
    try:
        await _wait_for(lambda: len(api.calls_of("sendMessage")) >= 4)
        await asyncio.sleep(0.3)
    finally:
        await bot.stop()
    sends = api.calls_of("sendMessage")
    assert [int(s["chat_id"]) for s in sends] == [CHAT] * 4
    assert sends[0]["text"].startswith("[sahte] Bağlam ne kadar? sorusunun yanıtı.") and "Yeni model çıktı</a>" in sends[0]["text"]
    assert sends[0]["reply_parameters"]["message_id"] == question
    assert sends[1]["text"] == "Şimdilik yalnızca yazı okuyabiliyorum."
    assert sends[2]["text"].startswith("Arşivde bu konuda bir şey bulamadım.") and sends[2]["reply_parameters"]["message_id"] == free
    assert "<b>Kaynaklar</b>\n[1] " in sends[3]["text"] and sends[3]["reply_parameters"]["message_id"] == asked
    assert [c.task for c in fake_llm.calls] == ["qa_item", "qa_archive"]
