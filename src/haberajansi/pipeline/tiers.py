"""Kademeler: adaylar puana göre bültenin bölümlerine dağıtılır (docs/01 Ö2, Ö3, Ö4)."""
from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Sequence
from datetime import timedelta

from haberajansi import timeutil
from haberajansi.config import BulletinSettings
from haberajansi.db import repo_bulletins, repo_items, repo_stories
from haberajansi.llm.schemas import normalize_category
from haberajansi.personalization import tags
from haberajansi.pipeline import score, tools
from haberajansi.pipeline.run import RunContext

SECTIONS = ("must", "skim", "focus", "tools", "rest", "digest", "offtopic")
# "Yeniden yükselme" (docs/01 Ö2): kaynak sayısı en az bu kadar arttıysa ya da
# Hacker News puanı iki katına çıkıp eşiği geçtiyse haber bir kez öne alınabilir.
RERISE_SOURCE_GAIN = 2
RERISE_HN_FACTOR = 2
RERISE_HN_MIN = 150
RERISE_LOOKBACK_DAYS = 3


def rerisen(story: sqlite3.Row) -> bool:
    """"Geri kalan"da gönderilmiş haber belirgin biçimde yükseldi mi? Bir kez çalışır."""
    if story["delivered_tier"] != "rest" or story["repromoted"]:
        return False
    parts = repo_stories.json_field(story, "score_parts")
    before = parts.get("delivered") or {}
    if parts.get("sources", 1) - before.get("sources", 1) >= RERISE_SOURCE_GAIN:
        return True
    hn_now, hn_before = parts.get("hn_points", 0), before.get("hn_points", 0)
    return hn_now > RERISE_HN_MIN and hn_before > 0 and hn_now >= RERISE_HN_FACTOR * hn_before


def candidate_ids(conn: sqlite3.Connection, window_start: str) -> list[int]:
    """Pencerede yeni maddesi olan haberler ve yükselmiş olabilecek "geri kalan" haberleri."""
    ids = set(repo_stories.window_story_ids(conn, window_start))
    since = timeutil.iso(timeutil.now() - timedelta(days=RERISE_LOOKBACK_DAYS))
    rows = conn.execute(
        "SELECT DISTINCT st.id FROM stories st JOIN items i ON i.story_id = st.id "
        "JOIN sources s ON s.id = i.source_id WHERE st.delivered_tier='rest' AND st.repromoted=0 "
        "AND st.delivered_at > ? AND s.kind='hackernews'", (since,)).fetchall()
    return sorted(ids | {r["id"] for r in rows})


def distribute(stories: Sequence[sqlite3.Row], settings: BulletinSettings, *, focus_tags: Sequence[str],
               release_story_ids: set[int]) -> dict[str, list[int]]:
    """Her adayı tam bir bölüme yerleştirir. Hiçbir aday düşmez; tavana takılan bir alt kademeye iner."""
    sections: dict[str, list[int]] = {name: [] for name in SECTIONS}
    must_categories: Counter[str] = Counter()
    skim_categories: Counter[str] = Counter()
    leftover: list[sqlite3.Row] = []
    for story in sorted(stories, key=lambda s: (-(s["score"] or 0), s["id"])):
        if story["kind"] == "digest":
            sections["digest"].append(story["id"])
            continue
        if story["is_tech"] == 0:
            # Teknolojiyle ilgisi olmayan haber (sağlık, spor, magazin) ayrı listede durur.
            sections["offtopic"].append(story["id"])
            continue
        relevance = story["relevance"] or 0
        category = normalize_category(story["category"])
        # Videolar ve sürüm notları kendi bölümlerinde gösterilir; çok önemli sürüm üst kademeye de girebilir.
        eligible = story["kind"] != "video" and (story["kind"] != "release" or relevance >= settings.release_top_relevance)
        if story["delivered_tier"] == "rest" and not rerisen(story):
            eligible = False
        if eligible and len(sections["must"]) < settings.must_count and relevance >= settings.must_min_relevance \
                and must_categories[category] < settings.category_cap_must:
            sections["must"].append(story["id"])
            must_categories[category] += 1
        elif eligible and len(sections["skim"]) < settings.skim_count and relevance >= settings.skim_min_relevance \
                and skim_categories[category] < settings.category_cap_skim:
            sections["skim"].append(story["id"])
            skim_categories[category] += 1
        else:
            leftover.append(story)
    focus = set(focus_tags)
    for story in leftover:
        if story["id"] in release_story_ids and len(sections["tools"]) < settings.tools_section_max:
            sections["tools"].append(story["id"])
        elif focus and story["kind"] != "video" and focus & set(repo_stories.tags_of(story)) \
                and len(sections["focus"]) < settings.focus_section_max:
            sections["focus"].append(story["id"])
        else:
            sections["rest"].append(story["id"])
    return sections


async def step_rank(ctx: RunContext) -> None:
    conn, settings = ctx.conn, ctx.cfg.settings
    ids = candidate_ids(conn, ctx.bulletin.window_start)
    stories = repo_stories.get_many(conn, ids)
    # Önceki bir bültende üst kademede gönderilmiş haber yeniden gelmez.
    stories = {sid: s for sid, s in stories.items() if s["delivered_tier"] not in repo_stories.TOP_TIERS}
    items = repo_stories.items_by_story(conn, list(stories))
    focus_tags = tags.focus_tags(conn)
    weights = score.tag_weights(conn)
    for story_id, story in stories.items():
        if not items[story_id]:
            continue
        pop, total, parts = score.score_story(story, items[story_id], settings.scoring,
                                              focus_tags=focus_tags, weights=weights)
        repo_stories.save_score(conn, story_id, pop, total, parts)
    release_ids = tools.release_story_ids(stories, items)
    # Yükselme adayı olarak bakılıp yükselmemiş, pencerede yeni maddesi de olmayan haber bültene girmez.
    in_window = set(repo_stories.window_story_ids(conn, ctx.bulletin.window_start))
    scored = repo_stories.get_many(conn, [sid for sid in stories if items[sid]])
    candidates = [s for s in scored.values() if s["id"] in in_window or rerisen(s)]
    sections = distribute(candidates, settings.bulletin, focus_tags=focus_tags, release_story_ids=release_ids)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, sections)
    ctx.stat(items_scanned=len(repo_items.window_items(conn, ctx.bulletin.window_start)),
             stories=sum(len(v) for v in sections.values()),
             **{f"n_{name}": len(v) for name, v in sections.items()})
