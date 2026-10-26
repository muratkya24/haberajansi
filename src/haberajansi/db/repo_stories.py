"""stories tablosu: aynı olayı anlatan maddelerin birleşimi."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from typing import Any

from haberajansi import timeutil

# Haberin ana kaynağı bu öncelikle seçilir (docs/01 Ö2). Araç sürüm notları resmî kaynak sayılır.
CATEGORY_PRIORITY = ("resmi", "arac", "blog", "haber", "bulten", "turkce", "youtube", "topluluk", "model")
# Başlık benzerliği ve model kümelemesiyle birleştirilmeyen türler; kendi bölümlerinde gösterilirler.
STANDALONE_KINDS = ("video", "release", "digest")
TOP_TIERS = ("must", "skim")

_ITEM_COLUMNS = ("i.*, s.name AS source_name, s.key AS source_key, s.category AS source_category, "
                 "s.weight AS source_weight, s.feedback_adj AS source_feedback, s.kind AS source_kind, "
                 "s.status AS source_status")


def get(conn: sqlite3.Connection, story_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM stories WHERE id=?", (story_id,)).fetchone()


def get_many(conn: sqlite3.Connection, story_ids: Sequence[int]) -> dict[int, sqlite3.Row]:
    if not story_ids:
        return {}
    marks = ",".join("?" * len(story_ids))
    rows = conn.execute(f"SELECT * FROM stories WHERE id IN ({marks})", list(story_ids)).fetchall()
    return {r["id"]: r for r in rows}


def items_of(conn: sqlite3.Connection, story_id: int) -> list[sqlite3.Row]:
    """Haberin maddeleri, kaynak bilgisiyle."""
    return conn.execute(f"SELECT {_ITEM_COLUMNS} FROM items i JOIN sources s ON s.id = i.source_id "
                        "WHERE i.story_id=? ORDER BY i.id", (story_id,)).fetchall()


def items_by_story(conn: sqlite3.Connection, story_ids: Sequence[int]) -> dict[int, list[sqlite3.Row]]:
    result: dict[int, list[sqlite3.Row]] = {sid: [] for sid in story_ids}
    if not story_ids:
        return result
    marks = ",".join("?" * len(story_ids))
    for row in conn.execute(f"SELECT {_ITEM_COLUMNS} FROM items i JOIN sources s ON s.id = i.source_id "
                            f"WHERE i.story_id IN ({marks}) ORDER BY i.id", list(story_ids)):
        result[row["story_id"]].append(row)
    return result


def tags_of(story: sqlite3.Row) -> list[str]:
    return json.loads(story["tags"] or "[]")


def json_field(story: sqlite3.Row, name: str) -> dict[str, Any]:
    return json.loads(story[name] or "{}")


def _priority(item: sqlite3.Row) -> tuple[int, str, int]:
    category = item["source_category"]
    rank = CATEGORY_PRIORITY.index(category) if category in CATEGORY_PRIORITY else len(CATEGORY_PRIORITY)
    return rank, item["published_at"] or item["fetched_at"], item["id"]


def canonical_item(items: Sequence[sqlite3.Row]) -> sqlite3.Row:
    return min(items, key=_priority)


def create(conn: sqlite3.Connection, item: sqlite3.Row) -> int:
    """Tek maddeden yeni haber açar ve maddeyi ona bağlar."""
    cur = conn.execute(
        "INSERT INTO stories(created_at, last_item_at, canonical_item_id, title, kind) VALUES(?, ?, ?, ?, ?)",
        (timeutil.iso(), item["fetched_at"], item["id"], item["title"], item["kind"]))
    story_id = int(cur.lastrowid)
    attach(conn, item["id"], story_id)
    return story_id


def attach(conn: sqlite3.Connection, item_id: int, story_id: int) -> None:
    conn.execute("UPDATE items SET story_id=? WHERE id=?", (story_id, item_id))


def refresh(conn: sqlite3.Connection, story_id: int) -> None:
    """Ana maddeyi öncelik sırasına göre yeniden seçer; başlık, tür ve son madde anı ondan gelir."""
    items = items_of(conn, story_id)
    if not items:
        return
    main = canonical_item(items)
    conn.execute("UPDATE stories SET canonical_item_id=?, title=?, kind=?, last_item_at=? WHERE id=?",
                 (main["id"], main["title"], main["kind"], max(i["fetched_at"] for i in items), story_id))


def merge(conn: sqlite3.Connection, keep_id: int, drop_id: int) -> None:
    """drop haberinin maddelerini ve bağlı kayıtlarını keep haberine taşır, drop haberini siler."""
    if keep_id == drop_id:
        return
    conn.execute("UPDATE items SET story_id=? WHERE story_id=?", (keep_id, drop_id))
    # Aynı bültende ikisi de varsa yalnızca kalan haberin satırı durur.
    conn.execute("DELETE FROM bulletin_entries WHERE story_id=? AND bulletin_id IN "
                 "(SELECT bulletin_id FROM bulletin_entries WHERE story_id=?)", (drop_id, keep_id))
    conn.execute("UPDATE bulletin_entries SET story_id=? WHERE story_id=?", (keep_id, drop_id))
    if conn.execute("SELECT 1 FROM story_state WHERE story_id=?", (keep_id,)).fetchone():
        conn.execute("DELETE FROM story_state WHERE story_id=?", (drop_id,))
    else:
        conn.execute("UPDATE story_state SET story_id=? WHERE story_id=?", (keep_id, drop_id))
    conn.execute("UPDATE OR IGNORE discussions SET story_id=? WHERE story_id=?", (keep_id, drop_id))
    conn.execute("DELETE FROM discussions WHERE story_id=?", (drop_id,))
    conn.execute("UPDATE try_tasks SET story_id=? WHERE story_id=?", (keep_id, drop_id))
    conn.execute("UPDATE events SET ref_id=? WHERE ref_type='story' AND ref_id=?", (keep_id, drop_id))
    conn.execute("DELETE FROM stories_fts WHERE rowid=?", (drop_id,))
    conn.execute("DELETE FROM stories WHERE id=?", (drop_id,))
    refresh(conn, keep_id)
    from haberajansi.qa import index

    if index.indexed(conn, keep_id):
        index.update(conn, keep_id)                       # arşivdeki haberin başlığı ya da metni değişmiş olabilir


def delete_empty(conn: sqlite3.Connection, story_id: int) -> bool:
    """Maddesi kalmamış, gönderilmemiş haberi siler."""
    row = conn.execute("SELECT delivered_tier, (SELECT COUNT(*) FROM items WHERE story_id=s.id) AS n "
                       "FROM stories s WHERE id=?", (story_id,)).fetchone()
    if row is None or row["n"] or row["delivered_tier"]:
        return False
    for table in ("bulletin_entries", "story_state", "discussions", "try_tasks"):
        conn.execute(f"DELETE FROM {table} WHERE story_id=?", (story_id,))
    conn.execute("DELETE FROM stories_fts WHERE rowid=?", (story_id,))
    conn.execute("DELETE FROM stories WHERE id=?", (story_id,))
    return True


def window_story_ids(conn: sqlite3.Connection, window_start: str) -> list[int]:
    """Pencerede yeni maddesi olan haberler."""
    rows = conn.execute("SELECT DISTINCT story_id FROM items WHERE fetched_at > ? AND is_backfill = 0 "
                        "AND story_id IS NOT NULL ORDER BY story_id", (window_start,)).fetchall()
    return [r["story_id"] for r in rows]


def recent_attached_items(conn: sqlite3.Connection, since: str) -> list[sqlite3.Row]:
    """Bir habere bağlı son maddeler: adres ve başlık eşleştirmesinin karşı tarafı."""
    return conn.execute("SELECT id, story_id, source_id, kind, title, url_canonical, fetched_at FROM items "
                        "WHERE story_id IS NOT NULL AND fetched_at > ? ORDER BY id", (since,)).fetchall()


def recently_delivered(conn: sqlite3.Connection, since: str, limit: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM stories WHERE delivered_at > ? ORDER BY delivered_at DESC, id DESC LIMIT ?",
                        (since, limit)).fetchall()


def save_triage(conn: sqlite3.Connection, story_id: int, *, status: str, is_tech: bool, relevance: float,
                category: str, tags: Sequence[str], title_tr: str, one_liner_tr: str | None,
                actionable: bool, fake: bool) -> None:
    conn.execute(
        "UPDATE stories SET triage_status=?, is_tech=?, relevance=?, category=?, tags=?, title_tr=?, "
        "one_liner_tr=?, actionable=?, fake=? WHERE id=?",
        (status, int(is_tech), relevance, category, json.dumps(list(tags), ensure_ascii=False), title_tr,
         one_liner_tr, int(actionable), int(fake), story_id))


def save_score(conn: sqlite3.Connection, story_id: int, popularity: float, score: float,
               parts: dict[str, Any]) -> None:
    conn.execute("UPDATE stories SET popularity=?, score=?, score_parts=? WHERE id=?",
                 (popularity, score, json.dumps(parts, ensure_ascii=False), story_id))


def save_brief(conn: sqlite3.Connection, story_id: int, brief: dict[str, Any] | None, status: str) -> None:
    conn.execute("UPDATE stories SET brief=?, brief_status=? WHERE id=?",
                 (json.dumps(brief, ensure_ascii=False) if brief is not None else None, status, story_id))


def save_lines(conn: sqlite3.Connection, story_id: int, title_tr: str, one_liner_tr: str) -> None:
    conn.execute("UPDATE stories SET title_tr=?, one_liner_tr=? WHERE id=?", (title_tr, one_liner_tr, story_id))


def mark_delivered(conn: sqlite3.Connection, bulletin_id: int) -> int:
    """Bültenin bölümlerine göre teslim bilgisini haberlere işler (gerçek gönderimden sonra).

    Daha önce üst kademede gönderilmiş haberin kaydı değişmez. "Geri kalan"dan üst kademeye çıkan
    haber "yeniden yükseldi" olarak işaretlenir; bu bir kez olur.
    """
    now = timeutil.iso()
    count = 0
    rows = conn.execute("SELECT e.section, s.* FROM bulletin_entries e JOIN stories s ON s.id = e.story_id "
                        "WHERE e.bulletin_id=?", (bulletin_id,)).fetchall()
    for row in rows:
        tier = row["section"] if row["section"] in TOP_TIERS else "rest"
        previous = row["delivered_tier"]
        if previous in TOP_TIERS:
            continue
        parts = json_field(row, "score_parts")
        parts["delivered"] = {"sources": parts.get("sources", 1), "hn_points": parts.get("hn_points", 0)}
        conn.execute(
            "UPDATE stories SET delivered_tier=?, delivered_bulletin_id=?, delivered_at=?, "
            "popularity_at_delivery=?, repromoted=?, score_parts=? WHERE id=?",
            (tier, bulletin_id, now, row["popularity"],
             1 if (previous == "rest" and tier in TOP_TIERS) else row["repromoted"],
             json.dumps(parts, ensure_ascii=False), row["id"]))
        count += 1
    return count
