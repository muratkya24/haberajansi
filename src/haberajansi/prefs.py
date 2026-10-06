"""Telegram'dan değişen ayarlar: settings tablosundaki değer dosyadaki varsayılanın önüne geçer."""
from __future__ import annotations

import sqlite3

from haberajansi.config import Config
from haberajansi.db import repo_misc

BULLETIN_TIME_KEY = "bulletin_time"
PAUSED_KEY = "paused"
REMINDER_TIME_KEY = "reminder_time"


def bulletin_time(conn: sqlite3.Connection, cfg: Config) -> str:
    return repo_misc.get_setting(conn, BULLETIN_TIME_KEY) or cfg.settings.bulletin.time


def set_bulletin_time(conn: sqlite3.Connection, value: str) -> None:
    repo_misc.set_setting(conn, BULLETIN_TIME_KEY, value)


def is_paused(conn: sqlite3.Connection) -> bool:
    return bool(repo_misc.get_setting(conn, PAUSED_KEY, False))


def set_paused(conn: sqlite3.Connection, paused: bool) -> None:
    repo_misc.set_setting(conn, PAUSED_KEY, paused)


def reminder_time(conn: sqlite3.Connection, cfg: Config) -> str | None:
    """Akşam hatırlatmasının saati; kapalıysa None. Telegram'dan kapatıldıysa kayıt False tutar."""
    stored = repo_misc.get_setting(conn, REMINDER_TIME_KEY)
    if stored is None:
        return cfg.settings.reminder.time
    return stored or None


def set_reminder_time(conn: sqlite3.Connection, value: str | None) -> None:
    repo_misc.set_setting(conn, REMINDER_TIME_KEY, value or False)


def weekly_day(conn: sqlite3.Connection, cfg: Config) -> str:
    return repo_misc.get_setting(conn, "weekly_day") or cfg.settings.weekly.day


def weekly_time(conn: sqlite3.Connection, cfg: Config) -> str:
    return repo_misc.get_setting(conn, "weekly_time") or cfg.settings.weekly.time


def set_weekly_schedule(conn: sqlite3.Connection, day: str, time: str) -> None:
    """Haftalık raporun günü (monday..sunday) ve saati (SS:DD)."""
    repo_misc.set_setting(conn, "weekly_day", day)
    repo_misc.set_setting(conn, "weekly_time", time)
