"""Sahte modelle üretilmiş kalıntıların temizliği.

Kuru çalıştırma sahte modelle yapıldıysa değerlendirme, özet ve bülten ayıklama sonuçları
veritabanında kalır. Gerçek modelle çalışan hat başlarken bunlar sıfırlanır ki yeniden üretilsin.
"""
from __future__ import annotations

import sqlite3

from haberajansi.db import repo_stories


def purge_fake(conn: sqlite3.Connection) -> dict[str, int]:
    """Gönderilmemiş haberlerdeki sahte model izlerini siler. Gönderilmiş haberlere dokunulmaz."""
    rows = conn.execute(
        "SELECT i.id, i.story_id FROM items i LEFT JOIN stories s ON s.id = i.story_id "
        "WHERE i.via_item_id IS NOT NULL AND json_extract(i.extra, '$.fake') = 1 "
        "AND (s.id IS NULL OR s.delivered_tier IS NULL)").fetchall()
    for row in rows:
        conn.execute("DELETE FROM items WHERE id=?", (row["id"],))
    for story_id in {r["story_id"] for r in rows if r["story_id"] is not None}:
        if not repo_stories.delete_empty(conn, story_id):
            repo_stories.refresh(conn, story_id)
    issues = conn.execute(
        "UPDATE items SET extra = json_remove(extra, '$.digested') "
        "WHERE kind='digest' AND json_extract(extra, '$.digested') = 'fake'").rowcount
    stories = conn.execute(
        "UPDATE stories SET triage_status='pending', is_tech=NULL, relevance=NULL, category=NULL, tags=NULL, "
        "title_tr=NULL, one_liner_tr=NULL, actionable=NULL, brief=NULL, brief_status='none', community=NULL, "
        "fake=0 WHERE fake=1 AND delivered_tier IS NULL").rowcount
    conn.execute("UPDATE video_notes SET summary=NULL WHERE json_extract(summary, '$.fake') = 1 "
                 "AND recommended_bulletin_id IS NULL")
    conn.execute("DELETE FROM try_tasks WHERE status='offered' AND json_extract(payload, '$.fake') = 1")
    return {"items": len(rows), "issues": issues, "stories": stories}
