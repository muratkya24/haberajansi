"""sources tablosu."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from haberajansi import timeutil
from haberajansi.config import SourceSpec

# Dosyadan eşitlenen alanlar. status, feedback_adj ve sağlık alanları çalışma sırasında değişir.
SYNCED_FIELDS = ("name", "kind", "category", "url", "lang", "schedule", "options", "weight")
FETCHED_STATUSES = ("active", "trial")


@dataclass
class Source:
    id: int
    key: str
    name: str
    kind: str
    category: str
    url: str
    lang: str
    schedule: str
    options: dict[str, Any]
    weight: float
    feedback_adj: float
    status: str
    added_by: str
    added_at: str
    trial_until: str | None
    etag: str | None
    last_modified: str | None
    last_fetch_at: str | None
    last_ok_at: str | None
    last_item_at: str | None
    fail_streak_days: int
    last_error: str | None


def _from_row(row: sqlite3.Row) -> Source:
    data = dict(row)
    data["options"] = json.loads(data["options"] or "{}")
    return Source(**data)


def _options_json(options: dict[str, Any]) -> str:
    return json.dumps(options, ensure_ascii=False, sort_keys=True)


def get(conn: sqlite3.Connection, source_id: int) -> Source | None:
    row = conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
    return _from_row(row) if row else None


def get_by_key(conn: sqlite3.Connection, key: str) -> Source | None:
    row = conn.execute("SELECT * FROM sources WHERE key=?", (key,)).fetchone()
    return _from_row(row) if row else None


def list_sources(conn: sqlite3.Connection, *, schedule: str | None = None,
                 statuses: Iterable[str] | None = None) -> list[Source]:
    sql, args = "SELECT * FROM sources WHERE 1=1", []
    if schedule:
        sql += " AND schedule=?"
        args.append(schedule)
    if statuses is not None:
        statuses = list(statuses)
        sql += f" AND status IN ({','.join('?' * len(statuses))})"
        args.extend(statuses)
    return [_from_row(r) for r in conn.execute(sql + " ORDER BY id", args)]


def insert(conn: sqlite3.Connection, spec: SourceSpec, *, added_by: str = "seed", status: str = "active",
           trial_until: str | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO sources(key, name, kind, category, url, lang, schedule, options, weight, status, "
        "added_by, added_at, trial_until) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (spec.key, spec.name, spec.kind, spec.category, spec.url, spec.lang, spec.schedule,
         _options_json(spec.options), spec.weight, status, added_by, timeutil.iso(), trial_until),
    )
    return int(cur.lastrowid)


def update_from_spec(conn: sqlite3.Connection, source: Source, spec: SourceSpec) -> list[str]:
    """Dosyadan gelen alanları günceller. Değişen alan adlarını döndürür."""
    changed = [f for f in SYNCED_FIELDS if getattr(source, f) != getattr(spec, f)]
    if not changed:
        return []
    values = [_options_json(spec.options) if f == "options" else getattr(spec, f) for f in changed]
    # Adres değiştiyse eski koşullu istek bilgisi geçersizdir.
    extra = ", etag=NULL, last_modified=NULL" if "url" in changed else ""
    conn.execute(f"UPDATE sources SET {', '.join(f + '=?' for f in changed)}{extra} WHERE id=?",
                 (*values, source.id))
    return changed


def set_status(conn: sqlite3.Connection, source_id: int, status: str) -> None:
    conn.execute("UPDATE sources SET status=? WHERE id=?", (status, source_id))


def record_success(conn: sqlite3.Connection, source_id: int, *, etag: str | None, last_modified: str | None,
                   last_item_at: str | None, keep_validators: bool = False) -> None:
    """Başarılı çekim: sağlık sayacı sıfırlanır. keep_validators 304 yanıtı içindir."""
    now = timeutil.iso()
    conn.execute(
        "UPDATE sources SET last_fetch_at=?, last_ok_at=?, fail_streak_days=0, last_error=NULL, "
        "last_item_at=MAX(COALESCE(last_item_at, ''), COALESCE(?, '')) WHERE id=?",
        (now, now, last_item_at, source_id),
    )
    conn.execute("UPDATE sources SET last_item_at=NULL WHERE id=? AND last_item_at=''", (source_id,))
    if not keep_validators:
        conn.execute("UPDATE sources SET etag=?, last_modified=? WHERE id=?", (etag, last_modified, source_id))


def record_failure(conn: sqlite3.Connection, source_id: int, error: str, *, count_day: bool) -> None:
    """Başarısız çekim. count_day doğruysa günlük başarısızlık sayacı 1 artar."""
    conn.execute(
        "UPDATE sources SET last_fetch_at=?, last_error=?, fail_streak_days=fail_streak_days+? WHERE id=?",
        (timeutil.iso(), error[:300], 1 if count_day else 0, source_id),
    )
