"""Messenger arayüzü ve sahte uygulaması. Bütün Telegram işlemleri bu arayüzden geçer."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Protocol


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
    async def send(self, text: str, keyboard: Keyboard | None = None,
                   reply_to: int | None = None) -> int: ...          # mesaj kimliği döner

    async def edit_text(self, message_id: int, text: str, keyboard: Keyboard | None = None) -> None: ...

    async def edit_keyboard(self, message_id: int, keyboard: Keyboard | None) -> None: ...

    async def answer_callback(self, callback_id: str, text: str | None = None) -> None: ...


@dataclass
class SentMessage:
    message_id: int
    text: str
    keyboard: Keyboard | None = None
    reply_to: int | None = None


@dataclass
class FakeMessenger:
    """Testler için: gönderilen ve düzenlenen her şeyi listede tutar."""
    sent: list[SentMessage] = field(default_factory=list)
    edits: list[tuple[str, int, str | None, Keyboard | None]] = field(default_factory=list)
    answers: list[tuple[str, str | None]] = field(default_factory=list)
    fail_on_send: set[int] = field(default_factory=set)   # kaçıncı gönderimde hata (1'den başlar)
    _next_id: int = 100
    _send_count: int = 0

    async def send(self, text: str, keyboard: Keyboard | None = None, reply_to: int | None = None) -> int:
        self._send_count += 1
        if self._send_count in self.fail_on_send:
            raise ConnectionError(f"sahte gönderim hatası ({self._send_count})")
        self._next_id += 1
        self.sent.append(SentMessage(self._next_id, text, keyboard, reply_to))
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
