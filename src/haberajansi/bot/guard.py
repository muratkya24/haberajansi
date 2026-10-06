"""Sahiplik: bot yalnızca sahibine yanıt verir (docs/05 bölüm 2)."""
from __future__ import annotations

import sqlite3

from haberajansi import log
from haberajansi.db import repo_misc

logger = log.get("bot")

OWNER_KEY = "owner_chat_id"
OWNER_NAME_KEY = "owner_name"


def owner_chat_id(conn: sqlite3.Connection) -> int | None:
    value = repo_misc.get_setting(conn, OWNER_KEY)
    return int(value) if value is not None else None


def owner_name(conn: sqlite3.Connection) -> str | None:
    return repo_misc.get_setting(conn, OWNER_NAME_KEY)


def is_owner(conn: sqlite3.Connection, chat_id: int | None) -> bool:
    owner = owner_chat_id(conn)
    return owner is not None and chat_id == owner


def check(conn: sqlite3.Connection, chat_id: int | None, what: str) -> bool:
    """Sahipse True. Değilse günlüğe tek satır yazar; çağıran yanıt vermez."""
    if is_owner(conn, chat_id):
        return True
    logger.info("sahip olmayan sohbet yok sayıldı: %s (%s)", chat_id, what)
    return False
