"""Messenger arayüzü, PTB ve sahte uygulamaları. Bütün Telegram işlemleri bu arayüzden geçer."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from typing import Any, Protocol

from haberajansi import log, timeutil

logger = log.get("bot")


@dataclass(frozen=True)
class Button:
    """Tek düğme: ya callback_data ya da url taşır."""
    text: str
    callback_data: str | None = None
    url: str | None = None

    def __post_init__(self) -> None:
        if (self.callback_data is None) == (self.url is None):
            raise ValueError("Düğme ya callback_data ya da url taşımalı")
        if self.callback_data is not None and len(self.callback_data.encode("utf-8")) > 64:
            raise ValueError(f"callback_data 64 baytı aşıyor: {self.callback_data!r}")


Keyboard = list[list[Button]]


def keyboard_to_json(keyboard: Keyboard | None) -> str | None:
    if not keyboard:
        return None
    rows = [[{k: v for k, v in asdict(b).items() if v is not None} for b in row] for row in keyboard]
    return json.dumps(rows, ensure_ascii=False)


def keyboard_from_json(text: str | None) -> Keyboard | None:
    if not text:
        return None
    return [[Button(**b) for b in row] for row in json.loads(text)]


class Messenger(Protocol):
    # preview_url: verilirse mesajın üstünde o adresin büyük görselli önizlemesi gösterilir.
    async def send(self, text: str, keyboard: Keyboard | None = None,
                   reply_to: int | None = None, preview_url: str | None = None) -> int: ...   # mesaj kimliği döner

    async def edit_text(self, message_id: int, text: str, keyboard: Keyboard | None = None) -> None: ...

    async def edit_keyboard(self, message_id: int, keyboard: Keyboard | None) -> None: ...

    async def answer_callback(self, callback_id: str, text: str | None = None) -> None: ...


@dataclass
class SentMessage:
    message_id: int
    text: str
    keyboard: Keyboard | None = None
    reply_to: int | None = None
    preview_url: str | None = None


@dataclass
class FakeMessenger:
    """Testler için: gönderilen ve düzenlenen her şeyi listede tutar."""
    sent: list[SentMessage] = field(default_factory=list)
    edits: list[tuple[str, int, str | None, Keyboard | None]] = field(default_factory=list)
    answers: list[tuple[str, str | None]] = field(default_factory=list)
    fail_on_send: set[int] = field(default_factory=set)   # kaçıncı gönderimde hata (1'den başlar)
    _next_id: int = 100
    _send_count: int = 0

    async def send(self, text: str, keyboard: Keyboard | None = None, reply_to: int | None = None,
                   preview_url: str | None = None) -> int:
        self._send_count += 1
        if self._send_count in self.fail_on_send:
            raise ConnectionError(f"sahte gönderim hatası ({self._send_count})")
        self._next_id += 1
        self.sent.append(SentMessage(self._next_id, text, keyboard, reply_to, preview_url))
        return self._next_id

    def _find(self, message_id: int) -> SentMessage:
        for message in self.sent:
            if message.message_id == message_id:
                return message
        raise KeyError(message_id)

    async def edit_text(self, message_id: int, text: str, keyboard: Keyboard | None = None) -> None:
        message = self._find(message_id)
        message.text, message.keyboard = text, keyboard
        self.edits.append(("text", message_id, text, keyboard))

    async def edit_keyboard(self, message_id: int, keyboard: Keyboard | None) -> None:
        self._find(message_id).keyboard = keyboard
        self.edits.append(("keyboard", message_id, None, keyboard))

    async def answer_callback(self, callback_id: str, text: str | None = None) -> None:
        self.answers.append((callback_id, text))


class PTBMessenger:
    """Gerçek Telegram: python-telegram-bot ile tek bir sohbete gönderir.

    Biçim (HTML) ve bağlantı önizlemesinin kapalı olması uygulamanın Defaults ayarından gelir;
    preview_url verilen mesajda önizleme açılır.
    """

    def __init__(self, bot: Any, chat_id: int, *, retry_after_max: int = 3) -> None:
        self.bot = bot
        self.chat_id = chat_id
        self.retry_after_max = retry_after_max

    @staticmethod
    def markup(keyboard: Keyboard | None) -> Any:
        if not keyboard:
            return None
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        return InlineKeyboardMarkup([[InlineKeyboardButton(b.text, callback_data=b.callback_data, url=b.url)
                                      for b in row] for row in keyboard])

    async def _call(self, make: Any, *, ignore: tuple[str, ...] = ()) -> Any:
        """Telegram 429 dönerse bildirdiği süre kadar bekler. ignore: yok sayılacak BadRequest metinleri."""
        from telegram.error import BadRequest, RetryAfter
        attempts = 0
        while True:
            try:
                return await make()
            except RetryAfter as exc:
                attempts += 1
                if attempts > self.retry_after_max:
                    raise
                wait = exc.retry_after
                await timeutil.sleep(wait.total_seconds() if isinstance(wait, timedelta) else float(wait))
            except BadRequest as exc:
                if any(text in str(exc).lower() for text in ignore):
                    return None
                raise

    async def send(self, text: str, keyboard: Keyboard | None = None, reply_to: int | None = None,
                   preview_url: str | None = None) -> int:
        from telegram import LinkPreviewOptions, ReplyParameters
        reply = ReplyParameters(message_id=reply_to, allow_sending_without_reply=True) if reply_to else None
        # Yalnızca gerektiğinde verilir: None açıkça verilirse Defaults ezilir ve her mesajda önizleme açılır.
        # is_disabled=False şart; verilmezse PTB, Defaults'taki is_disabled=True değerini bu seçeneğe de ekler.
        extra: dict[str, Any] = {}
        if preview_url:
            extra["link_preview_options"] = LinkPreviewOptions(is_disabled=False, url=preview_url,
                                                               prefer_large_media=True, show_above_text=True)
        message = await self._call(lambda: self.bot.send_message(
            self.chat_id, text, reply_markup=self.markup(keyboard), reply_parameters=reply, **extra))
        return int(message.message_id)

    async def edit_text(self, message_id: int, text: str, keyboard: Keyboard | None = None) -> None:
        await self._call(lambda: self.bot.edit_message_text(
            text, chat_id=self.chat_id, message_id=message_id, reply_markup=self.markup(keyboard)),
            ignore=("message is not modified",))

    async def edit_keyboard(self, message_id: int, keyboard: Keyboard | None) -> None:
        await self._call(lambda: self.bot.edit_message_reply_markup(
            chat_id=self.chat_id, message_id=message_id, reply_markup=self.markup(keyboard)),
            ignore=("message is not modified",))

    async def answer_callback(self, callback_id: str, text: str | None = None) -> None:
        # Çok eski basışa yanıt verilemez; basış yine işlenmiştir, yalnızca yanıt atlanır.
        await self._call(lambda: self.bot.answer_callback_query(callback_id, text=text),
                         ignore=("query is too old", "query id is invalid"))
