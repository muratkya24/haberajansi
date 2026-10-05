"""Kaynak sağlığı: başarı ve başarısızlık kaydı, bozuk kaynak listesi (docs/03 bölüm 4)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from haberajansi import timeutil
from haberajansi.db import repo_sources
from haberajansi.db.repo_sources import Source


@dataclass(frozen=True)
class BrokenSource:
    key: str
    name: str
    days: int
    error: str | None


def mark_success(conn: sqlite3.Connection, source: Source, *, etag: str | None, last_modified: str | None,
                 last_item_at: str | None, not_modified: bool = False) -> None:
    repo_sources.record_success(conn, source.id, etag=etag, last_modified=last_modified,
                                last_item_at=last_item_at, keep_validators=not_modified)


def mark_failure(conn: sqlite3.Connection, source: Source, error: str) -> None:
    """Sayaç günde en çok bir kez, o günün ilk denemesi de başarısızsa artar.

    Aynı gün daha önce bir deneme yapıldıysa ya başarılıydı (gün bozuk sayılmaz) ya da sayaç zaten arttı.
    """
    last = timeutil.parse_iso(source.last_fetch_at)
    attempted_today = last is not None and timeutil.local_date(last) == timeutil.local_date()
    repo_sources.record_failure(conn, source.id, error, count_day=not attempted_today)


def broken_sources(conn: sqlite3.Connection, min_days: int) -> list[BrokenSource]:
    """En az min_days gündür yanıt vermeyen, hâlâ çekilen kaynaklar."""
    rows = conn.execute(
        "SELECT key, name, fail_streak_days, last_error FROM sources "
        "WHERE fail_streak_days >= ? AND status IN ('active', 'trial') ORDER BY fail_streak_days DESC, name",
        (min_days,)).fetchall()
    return [BrokenSource(r["key"], r["name"], r["fail_streak_days"], r["last_error"]) for r in rows]
