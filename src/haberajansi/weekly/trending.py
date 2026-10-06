"""Yükselen depolar: GitHub Trending'in haftalık listesinden yapay zekâ ile ilgili olanlar (docs/01 Ö14)."""
from __future__ import annotations

import json
from typing import Any

from haberajansi import log, timeutil
from haberajansi.bot import render
from haberajansi.db import repo_sources
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.personalization import profile
from haberajansi.pipeline.run import RunContext
from haberajansi.sources import github_trending
from haberajansi.sources.orchestrate import describe_error
from haberajansi.weekly import run as weekly_run

logger = log.get("weekly")

SECTION = "trending"
MAX_REPOS = 5
DESCRIPTION_CHARS = 300


async def fetch(ctx: RunContext) -> None:
    """Sayfaları çeker; depolar raporun kaydında saklanır. Aynı rapor için ikinci kez çekilmez."""
    if "trending_repos" in ctx.bulletin.stats:
        return
    source = next((s for s in repo_sources.list_sources(ctx.conn, schedule="weekly")
                   if s.kind == "github_trending" and s.status in ("active", "trial")), None)
    if source is None:
        return
    try:
        repos = await github_trending.fetch(ctx.http, source)
    except Exception as exc:
        repo_sources.record_failure(ctx.conn, source.id, describe_error(exc), count_day=True)
        raise
    repo_sources.record_success(ctx.conn, source.id, etag=None, last_modified=None, last_item_at=timeutil.iso())
    ctx.stat(trending_repos=[repo.to_dict() for repo in repos])


def _fallback(repos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Model yokken: en çok yıldız alan depolar, kendi açıklamalarıyla."""
    top = sorted(repos, key=lambda r: (-r["stars_week"], r["name"]))[:MAX_REPOS]
    return [{"name": r["name"], "stars_week": r["stars_week"], "note": r["description"]} for r in top]


async def enrich(ctx: RunContext) -> None:
    repos = ctx.bulletin.stats.get("trending_repos")
    if not repos or "trending_pick" in ctx.bulletin.stats:
        return
    payload = [{"id": n, "name": r["name"], "description": r["description"][:DESCRIPTION_CHARS],
                "language": r["language"], "stars_week": r["stars_week"]} for n, r in enumerate(repos, start=1)]
    try:
        out = await run_task(ctx.conn, "trending_pick", {
            "profil": profile.profile_text(ctx.conn, ctx.cfg), "depolar_json": json.dumps(payload, ensure_ascii=False),
        }, bulletin_id=ctx.bulletin.id, cfg=ctx.cfg)
    except LLMError as exc:
        logger.warning("yükselen depolar seçilemedi, en çok yıldız alanlar gösteriliyor: %s", exc)
        ctx.stat(trending_pick=_fallback(repos), trending_fallback=True)
        return
    picked, seen = [], set()
    for item in out.items:
        # Kimlik girdideki kümeyle karşılaştırılır; bağlantı modelden değil depo adından gelir.
        if 1 <= item.id <= len(repos) and item.id not in seen:
            seen.add(item.id)
            repo = repos[item.id - 1]
            picked.append({"name": repo["name"], "stars_week": repo["stars_week"], "note": item.not_tr})
    ctx.stat(trending_pick=picked[:MAX_REPOS])


def build(ctx: RunContext) -> list[dict[str, Any]]:
    picked = ctx.bulletin.stats.get("trending_pick")
    if picked is None:
        return []                                 # sayfa alınamadı: bölüm atlanır, not başlıkta
    rows = [(p["name"], github_trending.REPO_URL.format(name=p["name"]), p["stars_week"], p["note"]) for p in picked]
    return [weekly_run.message(SECTION, render.trending_message(rows))]


weekly_run.register(weekly_run.Section(SECTION, "Yükselen depolar", fetch=fetch, enrich=enrich, compose=build))
