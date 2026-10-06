"""link_mentions ve candidates tabloları (kaynak keşfinin kanıtı ve adayları)."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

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


def first_mention_at(conn: sqlite3.Connection) -> str | None:
    return conn.execute("SELECT MIN(seen_at) FROM link_mentions").fetchone()[0]


def mentions_since(conn: sqlite3.Connection, since: str) -> list[sqlite3.Row]:
    """Pencere içindeki anmalar: anan kaynağın adı ve maddenin sinyalleriyle."""
    return conn.execute(
        "SELECT m.*, s.name AS via_name, i.extra AS item_extra FROM link_mentions m "
        "JOIN sources s ON s.id = m.via_source_id LEFT JOIN items i ON i.id = m.item_id "
        "WHERE m.seen_at >= ? ORDER BY m.seen_at, m.id", (since,)).fetchall()


def pending_youtube(conn: sqlite3.Connection, pending_key: str, since: str, limit: int) -> list[sqlite3.Row]:
    """Kanalı henüz çözülmemiş video anmaları, en yenisi önce."""
    return conn.execute("SELECT * FROM link_mentions WHERE site_key=? AND seen_at >= ? ORDER BY seen_at DESC, id DESC "
                        "LIMIT ?", (pending_key, since, limit)).fetchall()


def set_mention_site(conn: sqlite3.Connection, mention_id: int, site_key: str) -> None:
    """Anmanın site anahtarını değiştirir. Aynı (site, adres, kaynak) zaten kayıtlıysa yinelenen satır silinir."""
    cur = conn.execute("UPDATE OR IGNORE link_mentions SET site_key=? WHERE id=?", (site_key, mention_id))
    if cur.rowcount == 0:
        conn.execute("DELETE FROM link_mentions WHERE id=?", (mention_id,))


# --- candidates ---

def candidate(conn: sqlite3.Connection, candidate_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,)).fetchone()


def candidate_by_key(conn: sqlite3.Connection, site_key: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM candidates WHERE site_key=?", (site_key,)).fetchone()


def evidence_of(row: sqlite3.Row) -> dict[str, Any]:
    return json.loads(row["evidence"] or "{}")


def upsert_candidate(conn: sqlite3.Connection, site_key: str, site_kind: str, **fields: Any) -> int:
    """Adayı açar ya da verilen alanlarını günceller. evidence sözlük olarak verilir."""
    if "evidence" in fields:
        fields["evidence"] = json.dumps(fields["evidence"], ensure_ascii=False)
    row = candidate_by_key(conn, site_key)
    if row is None:
        columns = ["site_key", "site_kind", "first_seen_at", *fields]
        conn.execute(f"INSERT INTO candidates({', '.join(columns)}) VALUES({', '.join('?' * len(columns))})",
                     (site_key, site_kind, timeutil.iso(), *fields.values()))
        return int(candidate_by_key(conn, site_key)["id"])
    if fields:
        conn.execute(f"UPDATE candidates SET {', '.join(f'{name}=?' for name in fields)} WHERE id=?",
                     (*fields.values(), row["id"]))
    return int(row["id"])


def blocked_keys(conn: sqlite3.Connection) -> set[str]:
    """Önerilmeyecek adaylar: "bir daha sorma" denenler, eklenenler ve ertelenme süresi dolmamış olanlar."""
    rows = conn.execute("SELECT site_key FROM candidates WHERE status IN ('never', 'accepted') "
                        "OR (snooze_until IS NOT NULL AND snooze_until > ?)", (timeutil.iso(),))
    return {r["site_key"] for r in rows}


def open_candidates(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Önerilmiş, kararı bekleyen adaylar (en yeni öneri üstte)."""
    return conn.execute("SELECT * FROM candidates WHERE status IN ('suggested', 'no_feed') "
                        "ORDER BY suggested_at DESC, id DESC").fetchall()
