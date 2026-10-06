"""İşleyicilerin çalışma bağlamı. İşleyiciler PTB'yi tanımaz; testler bunları doğrudan çağırır."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from haberajansi.bot.messenger import Messenger
from haberajansi.config import Config
from haberajansi.sources.http import HttpClient


@dataclass
class BotContext:
    conn: sqlite3.Connection
    cfg: Config
    messenger: Messenger
    # Günlük hattı arka planda başlatır; başka hat çalışıyorsa False döner. Süreç dışında None.
    start_bulletin: Callable[[], bool] | None = None
    # Haftalık hattı arka planda başlatır; aynı kurallar.
    start_weekly: Callable[[], bool] | None = None
    # Komutların kullanacağı HTTP istemcisi (testlerde taklit); verilmezse komut kendi istemcisini açıp kapatır.
    http: HttpClient | None = None
    # İşlenen Telegram mesajının kimliği; soru yanıtları bu mesaja yanıt olarak gider.
    incoming_id: int | None = None
