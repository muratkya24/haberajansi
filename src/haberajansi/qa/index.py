"""Arama dizini: gönderilmiş haberler SQLite FTS5 tablosunda tutulur (docs/01 Ö15).

Dizine yalnızca gerçek bir bültende gönderilmiş haberler girer; kuru çalıştırmanın sahte metinleri girmez.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from haberajansi.db import repo_bulletins, repo_stories

MAX_TEXT_CHARS = 24000
BRIEF_FIELDS = ("ne_cikti", "neden_onemli", "dikkat")


def brief_text(story: sqlite3.Row) -> str:
    """Haberin özet metni: ana özetin alanları ve topluluk özeti."""
    brief = repo_stories.json_field(story, "brief")
    parts = [str(brief[name]) for name in BRIEF_FIELDS if brief.get(name)]
    parts += [f"{t.get('terim', '')}: {t.get('aciklama', '')}" for t in brief.get("terimler") or [] if isinstance(t, dict)]
    community = repo_stories.json_field(story, "community")
    if community.get("topluluk"):
        parts.append(str(community["topluluk"]))
    return "\n".join(parts)


def content_text(conn: sqlite3.Connection, story: sqlite3.Row) -> str:
    """Haberin okunmuş en uzun metni; yoksa maddelerinin kısa özetleri."""
    items = repo_stories.items_of(conn, story["id"])
    texts = [i["content_text"] for i in items if i["content_text"]]
    if texts:
        return max(texts, key=len)[:MAX_TEXT_CHARS]
    return "\n".join(dict.fromkeys(i["snippet"] for i in items if i["snippet"]))[:MAX_TEXT_CHARS]


def update(conn: sqlite3.Connection, story_id: int) -> bool:
    """Haberin dizin satırını güncel başlık, özet ve metinle yeniden yazar. Haber yoksa satır silinir."""
    conn.execute("DELETE FROM stories_fts WHERE rowid=?", (story_id,))
    story = repo_stories.get(conn, story_id)
    if story is None:
        return False
    conn.execute("INSERT INTO stories_fts(rowid, title, title_tr, one_liner_tr, brief_text, content_text) "
                 "VALUES(?, ?, ?, ?, ?, ?)", (story_id, story["title"], story["title_tr"] or "", story["one_liner_tr"] or "",
                                              brief_text(story), content_text(conn, story)))
    return True


def update_many(conn: sqlite3.Connection, story_ids: Iterable[int]) -> int:
    return sum(update(conn, story_id) for story_id in dict.fromkeys(story_ids))


def update_bulletin(conn: sqlite3.Connection, bulletin_id: int) -> int:
    """Gönderilen bültenin bütün haberlerini (geri kalanlar ve konu dışı dahil) dizine yazar."""
    sections = repo_bulletins.entries(conn, bulletin_id)
    return update_many(conn, [story_id for ids in sections.values() for story_id in ids])


def indexed(conn: sqlite3.Connection, story_id: int) -> bool:
    return conn.execute("SELECT 1 FROM stories_fts WHERE rowid=?", (story_id,)).fetchone() is not None


def rebuild(conn: sqlite3.Connection) -> int:
    """Dizini baştan kurar: gönderilmiş bütün haberler. Yazılan haber sayısını döndürür."""
    conn.execute("DELETE FROM stories_fts")
    rows = conn.execute("SELECT id FROM stories WHERE delivered_at IS NOT NULL ORDER BY id").fetchall()
    return update_many(conn, [r["id"] for r in rows])
