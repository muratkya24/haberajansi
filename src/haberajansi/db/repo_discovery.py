"""link_mentions tablosu (kaynak keşfinin kanıtı)."""
from __future__ import annotations

import sqlite3

from haberajansi import timeutil


def add_mention(conn: sqlite3.Connection, *, site_key: str, site_kind: str, url: str, title: str | None,
                via_source_id: int, signal: str, strength: float, item_id: int | None) -> bool:
    """Anmayı yazar. Aynı (site, adres, kaynak) ikinci kez eklenmez; gücü arttıysa güncellenir."""
    row = conn.execute("SELECT id, strength FROM link_mentions WHERE site_key=? AND url=? AND via_source_id=?",
                       (site_key, url, via_source_id)).fetchone()
    if row is not None:
        if strength > row["strength"]:
            conn.execute("UPDATE link_mentions SET strength=? WHERE id=?", (strength, row["id"]))
        return False
    conn.execute(
        "INSERT INTO link_mentions(seen_at, site_key, site_kind, url, title, via_source_id, signal, strength, "
        "item_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (timeutil.iso(), site_key, site_kind, url, (title or "")[:200] or None, via_source_id, signal,
         strength, item_id))
    return True


def mentions_for_site(conn: sqlite3.Connection, site_key: str) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM link_mentions WHERE site_key=? ORDER BY seen_at, id", (site_key,)).fetchall()
