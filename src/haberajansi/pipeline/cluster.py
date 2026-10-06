"""Kümeleme: maddeleri haberlere bağlar. Üç kademe: aynı adres, benzer başlık, model (docs/01 Ö2)."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import timedelta

from haberajansi import log, timeutil
from haberajansi.db import repo_items, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.pipeline.run import RunContext
from haberajansi.text.similarity import is_similar, normalize_title

logger = log.get("cluster")

# Modele verilen "eski" (gönderilmiş) başlıkların üst sınırı.
MAX_OLD_TITLES = 300
_BASE_VERSION = re.compile(r"\d+(?:\.\d+)+")


def release_key(item: sqlite3.Row) -> tuple[int, str] | None:
    """Aynı kaynağın aynı sürümü (ön sürümleriyle: 0.40.0-rc3, 0.40.0) tek haberde toplanır."""
    if item["kind"] != "release":
        return None
    match = _BASE_VERSION.search(item["title"])
    return (item["source_id"], match.group(0)) if match else None


def attach_items(ctx: RunContext) -> tuple[int, int]:
    """Birinci ve ikinci kademe. (yeni haber sayısı, var olan habere bağlanan madde sayısı) döndürür."""
    conn, dedup = ctx.conn, ctx.cfg.settings.dedup
    now = timeutil.now()
    url_since = timeutil.iso(now - timedelta(days=dedup.cluster_recent_days))
    title_since = timeutil.iso(now - timedelta(hours=dedup.window_hours))
    by_url: dict[str, int] = {}
    titles: list[tuple[str, int]] = []          # (normalize başlık, haber kimliği)
    by_release: dict[tuple[int, str], int] = {}
    for row in repo_stories.recent_attached_items(conn, min(url_since, title_since)):
        if row["kind"] == "digest":
            continue
        if row["fetched_at"] > url_since:
            by_url.setdefault(row["url_canonical"], row["story_id"])
            if (key := release_key(row)) is not None:
                by_release.setdefault(key, row["story_id"])
        if row["fetched_at"] > title_since and row["kind"] not in repo_stories.STANDALONE_KINDS:
            titles.append((normalize_title(row["title"]), row["story_id"]))

    created = attached = 0
    touched: set[int] = set()
    pending = [i for i in repo_items.window_items(conn, ctx.bulletin.window_start) if i["story_id"] is None]
    for item in pending:
        story_id = None
        mergeable = item["kind"] not in repo_stories.STANDALONE_KINDS
        if item["kind"] != "digest":
            # 1. kademe: aynı kanonik adres. Reddit ve Hacker News gönderisi bağladığı yazıyla birleşir.
            story_id = by_url.get(item["url_canonical"])
        release = release_key(item)
        if story_id is None and release is not None:
            story_id = by_release.get(release)
        normalized = normalize_title(item["title"])
        if story_id is None and mergeable:
            # 2. kademe: çok benzer başlık.
            story_id = next((sid for title, sid in titles if is_similar(normalized, title, dedup.title_ratio)), None)
        if story_id is None:
            story_id = repo_stories.create(conn, item)
            created += 1
        else:
            repo_stories.attach(conn, item["id"], story_id)
            attached += 1
        touched.add(story_id)
        if item["kind"] != "digest":
            by_url.setdefault(item["url_canonical"], story_id)
            if release is not None:
                by_release.setdefault(release, story_id)
            if mergeable:
                titles.append((normalized, story_id))
    for story_id in touched:
        repo_stories.refresh(conn, story_id)
    return created, attached


def valid_groups(groups: list[list[int]], new_ids: set[int], old_ids: set[int]) -> list[list[int]]:
    """Model çıktısının doğrulanması: kuralı bozan grup atılır.

    Bütün kimlikler girdide olmalı, hiçbir kimlik iki grupta olmamalı, bir grupta en çok bir "eski" başlık.
    """
    counts = Counter(i for group in groups for i in set(group))
    result = []
    for group in groups:
        members = list(dict.fromkeys(group))
        if len(members) < 2:
            continue
        if any(i not in new_ids and i not in old_ids for i in members):
            continue
        if any(counts[i] > 1 for i in members):
            continue
        if sum(1 for i in members if i in old_ids) > 1:
            continue
        result.append(members)
    return result


def _mergeable(story: sqlite3.Row) -> bool:
    return story["kind"] not in repo_stories.STANDALONE_KINDS


async def model_cluster(ctx: RunContext) -> int:
    """Üçüncü kademe: kalan başlıklar tek model çağrısıyla gruplanır. Birleştirilen haber sayısını döndürür."""
    conn, dedup = ctx.conn, ctx.cfg.settings.dedup
    window_ids = repo_stories.window_story_ids(conn, ctx.bulletin.window_start)
    stories = repo_stories.get_many(conn, window_ids)
    new = [s for s in stories.values() if s["delivered_tier"] is None and _mergeable(s)]
    if not new:
        return 0
    since = timeutil.iso(timeutil.now() - timedelta(days=dedup.cluster_recent_days))
    new_ids = {s["id"] for s in new}
    old = [s for s in repo_stories.recently_delivered(conn, since, MAX_OLD_TITLES)
           if s["id"] not in new_ids and _mergeable(s)]
    if len(new) + len(old) < 2:
        return 0
    payload = [{"id": s["id"], "title": s["title"]} for s in sorted(new, key=lambda s: s["id"])]
    payload += [{"id": s["id"], "title": s["title"], "eski": True} for s in old]
    try:
        out = await run_task(conn, "cluster", {"basliklar_json": json.dumps(payload, ensure_ascii=False)},
                             bulletin_id=ctx.bulletin.id, cfg=ctx.cfg)
    except LLMError as exc:
        # Bu kademe atlanır; birinci ve ikinci kademenin sonucu kullanılır.
        logger.warning("model kümelemesi atlandı: %s", exc)
        return 0
    old_ids = {s["id"] for s in old}
    merged = 0
    for group in valid_groups(out.groups, new_ids, old_ids):
        keep = next((i for i in group if i in old_ids), min(group))
        for story_id in group:
            if story_id != keep:
                repo_stories.merge(conn, keep, story_id)
                merged += 1
    return merged


async def step_cluster(ctx: RunContext) -> None:
    created, attached = attach_items(ctx)
    merged = await model_cluster(ctx)
    ctx.stat(stories_new=created, items_attached=attached, stories_merged=merged)
