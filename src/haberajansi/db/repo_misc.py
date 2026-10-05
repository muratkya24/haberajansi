"""settings tablosu (JSON değerler) ve olay kayıtları."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from haberajansi import timeutil


def get_setting(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO settings(key, value, updated_at) VALUES(?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, json.dumps(value, ensure_ascii=False), timeutil.iso()),
    )


def delete_setting(conn: sqlite3.Connection, key: str) -> None:
    conn.execute("DELETE FROM settings WHERE key=?", (key,))


def add_event(conn: sqlite3.Connection, type_: str, *, ref_type: str | None = None,
              ref_id: int | None = None, data: dict[str, Any] | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO events(at, type, ref_type, ref_id, data) VALUES(?, ?, ?, ?, ?)",
        (timeutil.iso(), type_, ref_type, ref_id, json.dumps(data or {}, ensure_ascii=False)),
    )
    return int(cur.lastrowid)
