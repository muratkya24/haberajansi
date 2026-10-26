"""bulletins, bulletin_entries ve bulletin_messages tabloları."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from haberajansi import timeutil

FAILED = "failed"


@dataclass
class Bulletin:
    id: int
    kind: str
    period_key: str
    window_start: str
    window_end: str
    stage: str
    dry_run: bool
    started_at: str
    finished_at: str | None
    sent_at: str | None
    stats: dict[str, Any]
    notices: list[str]
    error: str | None


def _from_row(row: sqlite3.Row) -> Bulletin:
    data = dict(row)
    data["dry_run"] = bool(data["dry_run"])
    data["stats"] = json.loads(data["stats"] or "{}")
    data["notices"] = json.loads(data["notices"] or "[]")
    return Bulletin(**data)


def get(conn: sqlite3.Connection, bulletin_id: int) -> Bulletin | None:
    row = conn.execute("SELECT * FROM bulletins WHERE id=?", (bulletin_id,)).fetchone()
    return _from_row(row) if row else None


def find(conn: sqlite3.Connection, kind: str, period_key: str, *, dry_run: bool) -> Bulletin | None:
    row = conn.execute("SELECT * FROM bulletins WHERE kind=? AND period_key=? AND dry_run=?",
                       (kind, period_key, int(dry_run))).fetchone()
    return _from_row(row) if row else None


def create(conn: sqlite3.Connection, *, kind: str, period_key: str, window_start: str, window_end: str,
           dry_run: bool, stage: str = "created") -> Bulletin:
    cur = conn.execute(
        "INSERT INTO bulletins(kind, period_key, window_start, window_end, stage, dry_run, started_at) "
        "VALUES(?, ?, ?, ?, ?, ?, ?)",
        (kind, period_key, window_start, window_end, stage, int(dry_run), timeutil.iso()))
    return get(conn, int(cur.lastrowid))  # type: ignore[return-value]


def delete(conn: sqlite3.Connection, bulletin_id: int) -> None:
    """Bülten kaydını ve bağlı satırlarını siler (kuru çalıştırma kaydını yenilemek için)."""
    conn.execute("DELETE FROM bulletin_messages WHERE bulletin_id=?", (bulletin_id,))
    conn.execute("DELETE FROM bulletin_entries WHERE bulletin_id=?", (bulletin_id,))
    conn.execute("UPDATE try_tasks SET bulletin_id=NULL WHERE bulletin_id=?", (bulletin_id,))
    conn.execute("UPDATE video_notes SET recommended_bulletin_id=NULL WHERE recommended_bulletin_id=?", (bulletin_id,))
    conn.execute("DELETE FROM bulletins WHERE id=?", (bulletin_id,))


def set_stage(conn: sqlite3.Connection, bulletin: Bulletin, stage: str) -> None:
    conn.execute("UPDATE bulletins SET stage=?, error=NULL WHERE id=?", (stage, bulletin.id))
    bulletin.stage, bulletin.error = stage, None


def set_error(conn: sqlite3.Connection, bulletin: Bulletin, error: str) -> None:
    conn.execute("UPDATE bulletins SET error=? WHERE id=?", (error[:500], bulletin.id))
    bulletin.error = error[:500]


def set_window_end(conn: sqlite3.Connection, bulletin: Bulletin, window_end: str) -> None:
    conn.execute("UPDATE bulletins SET window_end=? WHERE id=?", (window_end, bulletin.id))
    bulletin.window_end = window_end


def set_finished(conn: sqlite3.Connection, bulletin: Bulletin) -> None:
    bulletin.finished_at = timeutil.iso()
    conn.execute("UPDATE bulletins SET finished_at=? WHERE id=?", (bulletin.finished_at, bulletin.id))


def update_stats(conn: sqlite3.Connection, bulletin: Bulletin, **values: Any) -> None:
    bulletin.stats.update(values)
    conn.execute("UPDATE bulletins SET stats=? WHERE id=?",
                 (json.dumps(bulletin.stats, ensure_ascii=False), bulletin.id))


def add_notice(conn: sqlite3.Connection, bulletin: Bulletin, text: str) -> None:
    if text in bulletin.notices:
        return
    bulletin.notices.append(text)
    conn.execute("UPDATE bulletins SET notices=? WHERE id=?",
                 (json.dumps(bulletin.notices, ensure_ascii=False), bulletin.id))


# --- bulletin_entries ---

def replace_entries(conn: sqlite3.Connection, bulletin_id: int, sections: dict[str, list[int]]) -> None:
    """Bültenin bölümlerini baştan yazar: bölüm adı → sıralı haber kimlikleri."""
    conn.execute("DELETE FROM bulletin_entries WHERE bulletin_id=?", (bulletin_id,))
    conn.executemany(
        "INSERT INTO bulletin_entries(bulletin_id, story_id, section, position) VALUES(?, ?, ?, ?)",
        [(bulletin_id, story_id, section, position)
         for section, ids in sections.items() for position, story_id in enumerate(ids, start=1)])


def entries(conn: sqlite3.Connection, bulletin_id: int) -> dict[str, list[int]]:
    result: dict[str, list[int]] = {}
    for row in conn.execute("SELECT section, story_id FROM bulletin_entries WHERE bulletin_id=? "
                            "ORDER BY section, position", (bulletin_id,)):
        result.setdefault(row["section"], []).append(row["story_id"])
    return result


# --- bulletin_messages (gönderim kuyruğu) ---

def replace_messages(conn: sqlite3.Connection, bulletin_id: int, messages: list[dict[str, Any]]) -> None:
    """Gönderilmemiş mesajları silip kuyruğu yeniden yazar. Her mesaj: section, ref_id, body, keyboard, preview_url."""
    conn.execute("DELETE FROM bulletin_messages WHERE bulletin_id=?", (bulletin_id,))
    conn.executemany(
        "INSERT INTO bulletin_messages(bulletin_id, seq, section, ref_id, body, keyboard, preview_url) "
        "VALUES(?, ?, ?, ?, ?, ?, ?)",
        [(bulletin_id, seq, m["section"], m.get("ref_id"), m["body"], m.get("keyboard"), m.get("preview_url"))
         for seq, m in enumerate(messages, start=1)])


def messages(conn: sqlite3.Connection, bulletin_id: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM bulletin_messages WHERE bulletin_id=? ORDER BY seq", (bulletin_id,)).fetchall()


def pending_messages(conn: sqlite3.Connection, bulletin_id: int) -> list[sqlite3.Row]:
    """Henüz gönderilmemiş mesajlar, sırayla."""
    return conn.execute("SELECT * FROM bulletin_messages WHERE bulletin_id=? AND message_id IS NULL ORDER BY seq",
                        (bulletin_id,)).fetchall()


def mark_message_sent(conn: sqlite3.Connection, row_id: int, message_id: int) -> None:
    conn.execute("UPDATE bulletin_messages SET message_id=?, sent_at=? WHERE id=?",
                 (message_id, timeutil.iso(), row_id))


def message_by_telegram_id(conn: sqlite3.Connection, message_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM bulletin_messages WHERE message_id=? ORDER BY id DESC LIMIT 1",
                        (message_id,)).fetchone()


def set_sent(conn: sqlite3.Connection, bulletin: Bulletin) -> None:
    bulletin.sent_at = timeutil.iso()
    conn.execute("UPDATE bulletins SET sent_at=? WHERE id=?", (bulletin.sent_at, bulletin.id))


def latest(conn: sqlite3.Connection, kind: str = "daily") -> Bulletin | None:
    """Son gerçek (kuru olmayan) bülten kaydı."""
    row = conn.execute("SELECT * FROM bulletins WHERE kind=? AND dry_run=0 ORDER BY id DESC LIMIT 1",
                       (kind,)).fetchone()
    return _from_row(row) if row else None


def update_message(conn: sqlite3.Connection, bulletin_id: int, section: str, ref_id: int, *, body: str,
                   keyboard: str | None) -> None:
    """Kuyruktaki mesajın metnini ve klavyesini değiştirir (karar düğmelerinden sonra); yeniden gönderim bunu kullanır."""
    conn.execute("UPDATE bulletin_messages SET body=?, keyboard=? WHERE bulletin_id=? AND section=? AND ref_id=?",
                 (body, keyboard, bulletin_id, section, ref_id))


def close_message(conn: sqlite3.Connection, message_id: int, body: str) -> None:
    """Telegram kimliği verilen mesajın kuyruktaki kaydını yeni metinle ve klavyesiz yazar (karar düğmeleri)."""
    conn.execute("UPDATE bulletin_messages SET body=?, keyboard=NULL WHERE message_id=?", (body, message_id))


def sent_between(conn: sqlite3.Connection, kind: str, start: str, end: str) -> list[Bulletin]:
    """Verilen aralıkta gönderilmiş gerçek bültenler, gönderim sırasıyla."""
    rows = conn.execute("SELECT * FROM bulletins WHERE kind=? AND dry_run=0 AND stage='sent' AND sent_at >= ? "
                        "AND sent_at <= ? ORDER BY sent_at, id", (kind, start, end)).fetchall()
    return [_from_row(r) for r in rows]
