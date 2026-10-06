"""Eşleştirme: eslestir komutundan sonraki süre içinde /start yazan ilk sohbet sahip olur."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from haberajansi import log, timeutil
from haberajansi.bot import guard
from haberajansi.db import repo_misc

logger = log.get("bot")

PAIRING_KEY = "pairing_until"


def open_window(conn: sqlite3.Connection, minutes: int) -> datetime:
    until = timeutil.now() + timedelta(minutes=minutes)
    repo_misc.set_setting(conn, PAIRING_KEY, timeutil.iso(until))
    return until


def is_open(conn: sqlite3.Connection) -> bool:
    until = timeutil.parse_iso(repo_misc.get_setting(conn, PAIRING_KEY))
    return until is not None and timeutil.now() <= until


def try_pair(conn: sqlite3.Connection, chat_id: int, name: str) -> bool:
    """Sahip yoksa ve süre açıksa bu sohbeti sahip yapar."""
    if guard.owner_chat_id(conn) is not None or not is_open(conn):
        return False
    repo_misc.set_setting(conn, guard.OWNER_KEY, chat_id)
    repo_misc.set_setting(conn, guard.OWNER_NAME_KEY, name)
    repo_misc.delete_setting(conn, PAIRING_KEY)
    repo_misc.add_event(conn, "paired", data={"name": name})
    logger.info("sohbet sahip olarak eşleşti: %s", chat_id)
    return True


def reset(conn: sqlite3.Connection) -> None:
    for key in (guard.OWNER_KEY, guard.OWNER_NAME_KEY, PAIRING_KEY):
        repo_misc.delete_setting(conn, key)
