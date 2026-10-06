"""Kullanıcının haberlerle ilgili durumu: okundu, oy, izlendi."""
from __future__ import annotations

import sqlite3
from collections.abc import Collection
from datetime import date, timedelta

from haberajansi import timeutil
from haberajansi.db import repo_misc


def _row(conn: sqlite3.Connection, story_id: int) -> sqlite3.Row:
    if conn.execute("SELECT 1 FROM stories WHERE id=?", (story_id,)).fetchone() is None:
        raise LookupError(f"haber yok: {story_id}")
    conn.execute("INSERT OR IGNORE INTO story_state(story_id) VALUES(?)", (story_id,))
    return conn.execute("SELECT * FROM story_state WHERE story_id=?", (story_id,)).fetchone()


def toggle_read(conn: sqlite3.Connection, story_id: int) -> bool:
    """Okundu durumunu aç-kapa yapar, yeni durumu döndürür ve olayı kaydeder."""
    read = _row(conn, story_id)["read_at"] is None
    conn.execute("UPDATE story_state SET read_at=? WHERE story_id=?", (timeutil.iso() if read else None, story_id))
    repo_misc.add_event(conn, "read" if read else "unread", ref_type="story", ref_id=story_id)
    return read


def set_vote(conn: sqlite3.Connection, story_id: int, value: int) -> tuple[int, int]:
    """Oy verir; aynı oya ikinci basış sıfırlar. (önceki oy, yeni oy) döndürür."""
    if value not in (1, -1):
        raise ValueError(f"geçersiz oy: {value}")
    previous = int(_row(conn, story_id)["vote"])
    new = 0 if previous == value else value
    conn.execute("UPDATE story_state SET vote=?, voted_at=? WHERE story_id=?", (new, timeutil.iso(), story_id))
    repo_misc.add_event(conn, "vote", ref_type="story", ref_id=story_id, data={"vote": new, "previous": previous})
    return previous, new


def read_ids(conn: sqlite3.Connection, story_ids: Collection[int]) -> set[int]:
    if not story_ids:
        return set()
    marks = ",".join("?" * len(story_ids))
    rows = conn.execute(f"SELECT story_id FROM story_state WHERE read_at IS NOT NULL AND story_id IN ({marks})",
                        list(story_ids))
    return {r["story_id"] for r in rows}


def votes(conn: sqlite3.Connection, story_ids: Collection[int]) -> dict[int, int]:
    if not story_ids:
        return {}
    marks = ",".join("?" * len(story_ids))
    rows = conn.execute(f"SELECT story_id, vote FROM story_state WHERE vote != 0 AND story_id IN ({marks})",
                        list(story_ids))
    return {r["story_id"]: int(r["vote"]) for r in rows}


def watched_ids(conn: sqlite3.Connection, item_ids: Collection[int]) -> set[int]:
    if not item_ids:
        return set()
    marks = ",".join("?" * len(item_ids))
    rows = conn.execute(f"SELECT item_id FROM video_notes WHERE watched_at IS NOT NULL AND item_id IN ({marks})",
                        list(item_ids))
    return {r["item_id"] for r in rows}


def must_read_days(conn: sqlite3.Connection) -> set[date]:
    """En az bir "mutlaka oku" haberinin okunduğu yerel günler."""
    rows = conn.execute(
        "SELECT DISTINCT st.read_at FROM story_state st WHERE st.read_at IS NOT NULL AND EXISTS ("
        "SELECT 1 FROM bulletin_entries e JOIN bulletins b ON b.id = e.bulletin_id "
        "WHERE e.story_id = st.story_id AND e.section = 'must' AND b.dry_run = 0)").fetchall()
    return {timeutil.local_date(timeutil.parse_iso(r["read_at"])) for r in rows}


def read_streak(conn: sqlite3.Connection) -> int:
    """Seri: en az bir "mutlaka oku" okunan ardışık gün sayısı. Bugün henüz okunmadıysa seri dünden sayılır."""
    days = must_read_days(conn)
    day = timeutil.local_date()
    if day not in days:
        day -= timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def section_progress(conn: sqlite3.Connection, bulletin_id: int, section: str) -> tuple[int, int]:
    """Bültenin bir bölümünde (okunan, toplam) haber sayısı."""
    row = conn.execute(
        "SELECT COUNT(*) AS total, COUNT(st.read_at) AS read FROM bulletin_entries e "
        "LEFT JOIN story_state st ON st.story_id = e.story_id WHERE e.bulletin_id=? AND e.section=?",
        (bulletin_id, section)).fetchone()
    return int(row["read"]), int(row["total"])
