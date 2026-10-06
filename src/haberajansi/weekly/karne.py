"""Karne: haftanın okuma durumu (docs/01 Ö9, docs/05 bölüm 4.3). /bugun aynı yardımcıları kullanır."""
from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass
from typing import Any

from haberajansi import timeutil
from haberajansi.bot import render
from haberajansi.db import repo_bulletins, repo_state, repo_stories
from haberajansi.pipeline.run import RunContext
from haberajansi.weekly import run as weekly_run

SECTION = "karne"
TOP_TAGS = 3
WEEK_DAYS = 7


@dataclass(frozen=True)
class Karne:
    bulletins: int                # gelen bülten sayısı
    days: int                     # dönemin gün sayısı (en çok 7)
    must: tuple[int, int]         # (okunan, toplam)
    skim: tuple[int, int]
    videos: int                   # izlenen video
    tasks: int                    # yapılan görev
    votes: int                    # verilen oy
    top_tags: list[str]           # en çok okunan etiketler
    streak: int


def section_progress(conn: sqlite3.Connection, bulletin_ids: list[int], section: str) -> tuple[int, int]:
    """Verilen bültenlerin bir bölümünde (okunan, toplam) haber sayısı. Aynı haber bir kez sayılır."""
    if not bulletin_ids:
        return 0, 0
    marks = ",".join("?" * len(bulletin_ids))
    row = conn.execute(
        f"SELECT COUNT(DISTINCT e.story_id) AS total, COUNT(DISTINCT CASE WHEN st.read_at IS NOT NULL "
        f"THEN e.story_id END) AS read FROM bulletin_entries e LEFT JOIN story_state st ON st.story_id = e.story_id "
        f"WHERE e.bulletin_id IN ({marks}) AND e.section=?", [*bulletin_ids, section]).fetchone()
    return int(row["read"]), int(row["total"])


def bulletin_progress(conn: sqlite3.Connection, bulletin_id: int) -> dict[str, Any]:
    """Tek bültenin durumu: must, skim (okunan, toplam); video (None yok, True izlendi); task durumu."""
    video = conn.execute("SELECT watched_at FROM video_notes WHERE recommended_bulletin_id=?", (bulletin_id,)).fetchone()
    task = conn.execute("SELECT status FROM try_tasks WHERE bulletin_id=? ORDER BY id DESC", (bulletin_id,)).fetchone()
    return {"must": section_progress(conn, [bulletin_id], "must"), "skim": section_progress(conn, [bulletin_id], "skim"),
            "video": None if video is None else video["watched_at"] is not None,
            "task": task["status"] if task else None}


def _count(conn: sqlite3.Connection, sql: str, start: str, end: str) -> int:
    return int(conn.execute(sql, (start, end)).fetchone()[0])


def compute(conn: sqlite3.Connection, start: str, end: str) -> Karne:
    """start ile end (UTC, ISO) arasındaki dönemin karnesi."""
    bulletins = [b.id for b in repo_bulletins.sent_between(conn, "daily", start, end)]
    first, last = timeutil.parse_iso(start), timeutil.parse_iso(end)
    days = min(WEEK_DAYS, (timeutil.local_date(last) - timeutil.local_date(first)).days + 1)
    read_rows = conn.execute("SELECT story_id FROM story_state WHERE read_at >= ? AND read_at <= ?", (start, end))
    tags: Counter[str] = Counter()
    for story in repo_stories.get_many(conn, [r["story_id"] for r in read_rows]).values():
        tags.update(repo_stories.tags_of(story))
    return Karne(
        bulletins=len(bulletins), days=max(1, days),
        must=section_progress(conn, bulletins, "must"), skim=section_progress(conn, bulletins, "skim"),
        videos=_count(conn, "SELECT COUNT(*) FROM video_notes WHERE watched_at >= ? AND watched_at <= ?", start, end),
        tasks=_count(conn, "SELECT COUNT(*) FROM try_tasks WHERE status='done' AND decided_at >= ? AND decided_at <= ?",
                     start, end),
        votes=_count(conn, "SELECT COUNT(*) FROM story_state WHERE vote != 0 AND voted_at >= ? AND voted_at <= ?",
                     start, end),
        top_tags=[tag for tag, _ in sorted(tags.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_TAGS]],
        streak=repo_state.read_streak(conn))


def build(ctx: RunContext) -> list[dict[str, Any]]:
    karne = compute(ctx.conn, ctx.bulletin.window_start, ctx.bulletin.window_end)
    if not karne.bulletins:
        return []                                # bültensiz hafta: başlık bunu söyler, boş karne gönderilmez
    return [weekly_run.message(SECTION, render.karne_message(**vars(karne)))]


weekly_run.register(weekly_run.Section(SECTION, "Karne", compose=build))
