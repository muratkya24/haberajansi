"""Bültenin kapsadığı zaman aralığı (docs/02 bölüm 7)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from haberajansi import timeutil
from haberajansi.config import Settings


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime
    first_run: bool          # daha önce gönderilmiş günlük bülten yok

    @property
    def hours(self) -> float:
        return (self.end - self.start).total_seconds() / 3600


def last_sent_window_end(conn: sqlite3.Connection) -> datetime | None:
    row = conn.execute(
        "SELECT window_end FROM bulletins WHERE kind='daily' AND dry_run=0 AND stage='sent' "
        "ORDER BY window_end DESC LIMIT 1").fetchone()
    return timeutil.parse_iso(row["window_end"]) if row else None


def compute_window(conn: sqlite3.Connection, settings: Settings, now: datetime | None = None) -> Window:
    """Başlangıç son gönderilen bültenin bitişidir; yoksa son 48 saat. 7 günden eskiye gitmez."""
    end = now or timeutil.now()
    previous = last_sent_window_end(conn)
    start = previous or end - timedelta(hours=settings.bulletin.first_run_window_hours)
    start = max(start, end - timedelta(days=settings.bulletin.max_window_days))
    return Window(start=min(start, end), end=end, first_run=previous is None)
