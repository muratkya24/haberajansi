"""Okur profili: Telegram'dan değiştirildiyse veritabanından, yoksa config/profile.md."""
from __future__ import annotations

import sqlite3

from haberajansi.config import Config
from haberajansi.db import repo_misc


def profile_text(conn: sqlite3.Connection, cfg: Config) -> str:
    return repo_misc.get_setting(conn, "profile_text") or cfg.profile


def set_profile_text(conn: sqlite3.Connection, text: str) -> None:
    repo_misc.set_setting(conn, "profile_text", text.strip())
