from types import SimpleNamespace as NS

import pytest

from haberajansi import cli
from haberajansi.bot import app as bot_app
from haberajansi.bot import commands, guard, pairing, render
from haberajansi.bot.context import BotContext
from haberajansi.bot.messenger import FakeMessenger

TOKEN = "123456:TEST-belirtec"


@pytest.fixture
def ctx(conn, cfg, clock, messenger):
    return BotContext(conn=conn, cfg=cfg, messenger=messenger)


async def test_first_start_inside_window_becomes_owner(ctx, conn, messenger, clock):
    pairing.open_window(conn, 10)
    clock.advance(minutes=9)
    await commands.handle_start(ctx, 111, "Murat")
    assert guard.owner_chat_id(conn) == 111 and guard.owner_name(conn) == "Murat"
    assert "Merhaba Murat" in messenger.sent[0].text and "08:00" in messenger.sent[0].text
    assert not pairing.is_open(conn)                     # süre kapanır, ikinci sohbet sahip olamaz
    await commands.handle_start(ctx, 222, "Başkası")
    assert guard.owner_chat_id(conn) == 111 and len(messenger.sent) == 1


async def test_start_outside_window_does_not_pair(ctx, conn, messenger, clock):
    await commands.handle_start(ctx, 111, "Murat")       # süre hiç açılmadı
    pairing.open_window(conn, 10)
    clock.advance(minutes=11)
    await commands.handle_start(ctx, 111, "Murat")       # süre doldu
    assert guard.owner_chat_id(conn) is None
    assert [m.text for m in messenger.sent] == [render.pair_first()] * 2


async def test_owner_start_gets_welcome_and_name_is_escaped(ctx, conn, messenger):
    pairing.open_window(conn, 10)
    await commands.handle_start(ctx, 111, "<b>Ad</b>")
    assert "&lt;b&gt;Ad&lt;/b&gt;" in messenger.sent[0].text
    await commands.handle_start(ctx, 111, "x")
    assert "çalışıyor" in messenger.sent[1].text
    assert conn.execute("SELECT COUNT(*) FROM events WHERE type='paired'").fetchone()[0] == 1


async def test_reset_clears_owner(conn, clock):
    pairing.open_window(conn, 10)
    assert pairing.try_pair(conn, 5, "A")
    pairing.reset(conn)
    assert guard.owner_chat_id(conn) is None and not pairing.is_open(conn)


def _update(chat_id, text=None, *, data=None):
    message = NS(text=text, message_id=7, reply_to_message=None, reply_markup=None)
    query = NS(data=data, id="cb1", message=message) if data else None
    return NS(effective_message=message, effective_chat=NS(id=chat_id),
              effective_user=NS(full_name="Biri"), callback_query=query)


@pytest.fixture
def bot(conn, cfg, clock, monkeypatch):
    bot = bot_app.TelegramBot(conn, cfg, TOKEN)
    boxes: dict[int, FakeMessenger] = {}
    monkeypatch.setattr(bot, "messenger", lambda chat_id=None: boxes.setdefault(chat_id, FakeMessenger()))
    bot.boxes = boxes
    return bot


async def test_stranger_gets_no_reply(bot, conn, caplog):
    pairing.open_window(conn, 10)
    pairing.try_pair(conn, 111, "Murat")
    with caplog.at_level("INFO"):
        await bot._on_command(_update(999, "/yardim"), None)
        await bot._on_command(_update(999, "/start"), None)
        await bot._on_message(_update(999, "merhaba"), None)
        await bot._on_callback(_update(999, data="r:1"), None)
    assert all(not box.sent and not box.answers for box in bot.boxes.values())
    assert sum("sahip olmayan sohbet" in r.message for r in caplog.records) == 4
    await bot._on_command(_update(111, "/start@haber_bot"), None)
    await bot._on_message(_update(111, None), None)
    assert [m.text for m in bot.boxes[111].sent][1] == render.text_only()


async def test_unknown_command_and_split(bot, conn):
    pairing.open_window(conn, 10)
    pairing.try_pair(conn, 111, "Murat")
    await bot._on_command(_update(111, "/olmayan şey"), None)
    assert bot.boxes[111].sent[0].text == render.unknown_command()
    assert bot_app.split_command("/Saat@bot  08:30 ") == ("saat", "08:30")


def test_missing_token_is_clear_error(project, capsys):
    with pytest.raises(bot_app.BotSetupError) as exc:
        bot_app.require_token()
    assert "TELEGRAM_BOT_TOKEN" in str(exc.value) and "BotFather" in str(exc.value)
    assert cli.main(["eslestir"]) == 1
    assert "Telegram belirteci yok" in capsys.readouterr().out


def test_malformed_token_is_clear_error(project):
    with pytest.raises(bot_app.BotSetupError) as exc:
        bot_app.build_application("")
    assert str(exc.value) == render.token_invalid()


def test_messenger_needs_owner(conn, cfg):
    bot = bot_app.TelegramBot(conn, cfg, TOKEN)
    with pytest.raises(bot_app.BotSetupError):
        bot.messenger()
    assert bot.messenger(5).chat_id == 5


class _FakeBot:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def _next(self, name, *args, **kwargs):
        self.calls.append((name, args, kwargs))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def send_message(self, *args, **kwargs):
        return await self._next("send", *args, **kwargs)

    async def edit_message_reply_markup(self, *args, **kwargs):
        return await self._next("edit_keyboard", *args, **kwargs)

    async def answer_callback_query(self, *args, **kwargs):
        return await self._next("answer", *args, **kwargs)


async def test_ptb_messenger_waits_on_retry_after_and_ignores_stale(clock):
    from telegram.error import BadRequest, RetryAfter

    from haberajansi.bot.messenger import Button, PTBMessenger

    fake = _FakeBot([RetryAfter(7), NS(message_id=42), BadRequest("Message is not modified"),
                     BadRequest("Query is too old and response timeout expired"), BadRequest("Chat not found")])
    messenger = PTBMessenger(fake, 111)
    assert await messenger.send("merhaba", [[Button("Okudum", callback_data="r:1")]], reply_to=5) == 42
    assert clock.sleeps == [7]
    name, args, kwargs = fake.calls[1]
    assert args == (111, "merhaba") and kwargs["reply_parameters"].message_id == 5
    assert kwargs["reply_markup"].inline_keyboard[0][0].callback_data == "r:1"
    await messenger.edit_keyboard(42, None)                  # "değişmedi" yok sayılır
    await messenger.answer_callback("cb", "Okundu")          # çok eski basış yok sayılır
    with pytest.raises(BadRequest):
        await messenger.send("x")
