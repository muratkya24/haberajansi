"""Haftanın 10'u ve haftanın özeti (docs/01 Ö9)."""
from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Sequence
from typing import Any

from haberajansi import log
from haberajansi.bot import keyboards, render
from haberajansi.db import repo_bulletins, repo_state, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.llm.schemas import normalize_category
from haberajansi.personalization import tags
from haberajansi.pipeline import compose
from haberajansi.pipeline.run import RunContext
from haberajansi.weekly import run as weekly_run

logger = log.get("weekly")

SECTION = "top10"
# Konu dışı sayılanlar ve bülten sayıları haftanın sıralamasına girmez.
EXCLUDED_SECTIONS = ("offtopic", "digest")
SUMMARY_INPUT = 20


def week_story_ids(conn: sqlite3.Connection, bulletin_ids: Sequence[int]) -> list[int]:
    """Haftanın günlük bültenlerinde yer almış haberler."""
    if not bulletin_ids:
        return []
    marks = ",".join("?" * len(bulletin_ids))
    skip = ",".join("?" * len(EXCLUDED_SECTIONS))
    rows = conn.execute(f"SELECT DISTINCT story_id FROM bulletin_entries WHERE bulletin_id IN ({marks}) "
                        f"AND section NOT IN ({skip}) ORDER BY story_id", [*bulletin_ids, *EXCLUDED_SECTIONS])
    return [r["story_id"] for r in rows]


def ranked(conn: sqlite3.Connection, story_ids: Sequence[int]) -> list[sqlite3.Row]:
    stories = repo_stories.get_many(conn, list(story_ids)).values()
    return sorted(stories, key=lambda s: (-(s["score"] or 0), s["id"]))


def select(stories: Sequence[sqlite3.Row], count: int, category_cap: int) -> list[int]:
    """Puana göre ilk `count` haber; aynı kategoriden en çok `category_cap`."""
    chosen: list[int] = []
    per_category: Counter[str] = Counter()
    for story in stories:
        category = normalize_category(story["category"])
        if per_category[category] >= category_cap:
            continue
        chosen.append(story["id"])
        per_category[category] += 1
        if len(chosen) == count:
            break
    return chosen


async def enrich(ctx: RunContext) -> None:
    conn, weekly = ctx.conn, ctx.cfg.settings.weekly
    stories = ranked(conn, week_story_ids(conn, [b.id for b in weekly_run.week_bulletins(ctx)]))
    repo_bulletins.replace_entries(conn, ctx.bulletin.id,
                                   {SECTION: select(stories, weekly.top_count, weekly.top_category_cap)})
    if not stories or ctx.bulletin.stats.get("summary_checked"):
        return
    lines = [f"- {s['title_tr'] or s['title']}: {s['one_liner_tr'] or ''}".rstrip(": ") for s in stories[:SUMMARY_INPUT]]
    try:
        out = await run_task(conn, "weekly_summary", {
            "etiket_sozlugu": tags.prompt_lines(tags.dictionary(conn, ctx.cfg)), "haberler": "\n".join(lines),
        }, bulletin_id=ctx.bulletin.id, cfg=ctx.cfg)
    except LLMError as exc:
        logger.warning("haftanın özeti yazılamadı: %s", exc)       # özet paragrafı atlanır
        return
    ctx.stat(summary=out.ozet, summary_checked=True)


def build(ctx: RunContext) -> list[dict[str, Any]]:
    conn = ctx.conn
    ids = repo_bulletins.entries(conn, ctx.bulletin.id).get(SECTION, [])
    if not ids:
        return [weekly_run.message(SECTION, render.top10_empty(len(weekly_run.week_bulletins(ctx))))]
    views = compose.story_views(conn, ids)
    read = repo_state.read_ids(conn, ids)
    rows = [(number, view, view.id in read) for number, view in enumerate(views, start=1)]
    # Düğmeler yalnızca okunmamışlar içindir ve okundu işaretler.
    keyboard = keyboards.skim_keyboard([(number, view.id, False) for number, view, done in rows if not done])
    return [weekly_run.message(SECTION, render.top10_message(rows), keyboard or None)]


weekly_run.register(weekly_run.Section(SECTION, "Haftanın 10'u", enrich=enrich, compose=build))
