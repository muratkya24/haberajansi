"""items tablosu."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from haberajansi import timeutil
from haberajansi.db.repo_sources import Source
from haberajansi.text import htmlutil, urls

if TYPE_CHECKING:
    from haberajansi.sources.base import RawItem

# Yeniden çekimde güncellenen popülerlik sinyalleri. Değer büyüdüyse yazılır.
SIGNAL_KEYS = ("hn_points", "hn_comments", "hf_upvotes")


@dataclass
class InsertReport:
    new_ids: list[int] = field(default_factory=list)
    updated_ids: list[int] = field(default_factory=list)
    backfill: int = 0


def known_external_ids(conn: sqlite3.Connection, source_id: int) -> set[str]:
    return {r["external_id"] for r in
            conn.execute("SELECT external_id FROM items WHERE source_id=?", (source_id,))}


def insert_items(conn: sqlite3.Connection, source: Source, raw_items: Sequence[RawItem], *,
                 partial_chars: int, is_backfill: Callable[[RawItem], bool] = lambda raw: raw.backfill,
                 via_item_id: int | None = None) -> InsertReport:
    """Maddeleri yazar. Aynı (source_id, external_id) ikinci kez eklenmez, yalnızca sinyalleri güncellenir."""
    report = InsertReport()
    fetched_at = timeutil.iso()
    for raw in raw_items:
        title = htmlutil.clean_title(raw.title)
        if not raw.external_id or not raw.url or not title:
            continue
        row = conn.execute("SELECT id, extra FROM items WHERE source_id=? AND external_id=?",
                           (source.id, raw.external_id)).fetchone()
        if row is not None:
            if _merge_signals(conn, row, raw.extra):
                report.updated_ids.append(row["id"])
            continue
        text = raw.content_text
        if text is None and raw.content_html:
            text = htmlutil.strip_html(raw.content_html)
        # Akış tam metin verdiyse sayfa ayrıca çekilmez. Kısa içerik yalnızca özet sayılır.
        has_text = bool(text) and len(text) > partial_chars
        backfill = bool(is_backfill(raw))
        cur = conn.execute(
            "INSERT INTO items(source_id, external_id, kind, url, url_canonical, discussion_url, title, author, "
            "published_at, fetched_at, snippet, content_text, content_status, lang, extra, via_item_id, "
            "is_backfill) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (source.id, raw.external_id, raw.kind, raw.url, urls.canonical_url(raw.url), raw.discussion_url,
             title, raw.author, timeutil.iso(raw.published_at) if raw.published_at else None, fetched_at,
             raw.snippet or None, text if has_text else None, "ok" if has_text else "none", source.lang,
             json.dumps(raw.extra, ensure_ascii=False), via_item_id, int(backfill)),
        )
        report.new_ids.append(int(cur.lastrowid))
        report.backfill += int(backfill)
    return report


def _merge_signals(conn: sqlite3.Connection, row: sqlite3.Row, new_extra: dict[str, Any]) -> bool:
    extra = json.loads(row["extra"] or "{}")
    changed = False
    for key in SIGNAL_KEYS:
        value = new_extra.get(key)
        if value is not None and value > (extra.get(key) or 0):
            extra[key] = value
            changed = True
    if changed:
        conn.execute("UPDATE items SET extra=? WHERE id=?", (json.dumps(extra, ensure_ascii=False), row["id"]))
    return changed


def get(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()


def get_many(conn: sqlite3.Connection, item_ids: Sequence[int]) -> list[sqlite3.Row]:
    if not item_ids:
        return []
    marks = ",".join("?" * len(item_ids))
    return conn.execute(f"SELECT * FROM items WHERE id IN ({marks}) ORDER BY id", list(item_ids)).fetchall()


def extra_of(row: sqlite3.Row) -> dict[str, Any]:
    return json.loads(row["extra"] or "{}")


def set_extra(conn: sqlite3.Connection, item_id: int, extra: dict[str, Any]) -> None:
    conn.execute("UPDATE items SET extra=? WHERE id=?", (json.dumps(extra, ensure_ascii=False), item_id))


def set_content(conn: sqlite3.Connection, item_id: int, text: str | None, status: str) -> None:
    conn.execute("UPDATE items SET content_text=?, content_status=? WHERE id=?", (text, status, item_id))


def window_items(conn: sqlite3.Connection, window_start: str, *, kind: str | None = None) -> list[sqlite3.Row]:
    """Pencerede çekilmiş, "geçmiş" olmayan maddeler (pencere fetched_at değerine göre uygulanır)."""
    sql = "SELECT * FROM items WHERE fetched_at > ? AND is_backfill = 0"
    params: list[Any] = [window_start]
    if kind is not None:
        sql += " AND kind = ?"
        params.append(kind)
    return conn.execute(sql + " ORDER BY id", params).fetchall()
