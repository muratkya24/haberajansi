"""Topluluk ne diyor: "mutlaka oku" haberinin Hacker News ya da Reddit yorumlarının özeti (docs/01 Ö7)."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from haberajansi import log, timeutil
from haberajansi.db import repo_bulletins, repo_items, repo_stories
from haberajansi.llm import registry
from haberajansi.llm.base import AuthError, BudgetExceeded, LLMError
from haberajansi.llm.runner import run_task
from haberajansi.pipeline.run import RunContext
from haberajansi.sources import reddit
from haberajansi.sources.rss import entry_content_html, parse_feed_bytes
from haberajansi.text import htmlutil

logger = log.get("community")

HN_ITEM_URL = "https://hn.algolia.com/api/v1/items/{id}"
PLATFORM_LABELS = {"hn": "Hacker News", "reddit": "Reddit"}
REDDIT_COMMENT_PREFIX = "t1_"


@dataclass(frozen=True)
class Discussion:
    platform: str               # hn|reddit
    url: str                    # tartışmanın okura gösterilen adresi
    fetch_url: str              # yorumların çekildiği adres


def find_discussion(items: Sequence[sqlite3.Row]) -> Discussion | None:
    """Haberin tartışması. İkisi de varsa Hacker News seçilir."""
    found: dict[str, Discussion] = {}
    for item in items:
        if not item["discussion_url"]:
            continue
        extra = repo_items.extra_of(item)
        if item["source_kind"] == "hackernews" and extra.get("hn_id"):
            found.setdefault("hn", Discussion("hn", item["discussion_url"], HN_ITEM_URL.format(id=extra["hn_id"])))
        elif item["source_kind"] == "reddit":
            found.setdefault("reddit", Discussion("reddit", item["discussion_url"],
                                                  reddit.comments_feed_url(item["discussion_url"])))
    return found.get("hn") or found.get("reddit")


def _join(comments: Sequence[str], max_chars: int) -> str:
    """Yorumları "- yazar: metin" satırlarıyla, sınırı aşmadan birleştirir. Yorum ortasından kesilmez."""
    lines: list[str] = []
    used = 0
    for comment in comments:
        if used + len(comment) + 1 > max_chars:
            break
        lines.append(comment)
        used += len(comment) + 1
    return "\n".join(lines)


def _count_tree(node: dict[str, Any]) -> int:
    children = node.get("children") or []
    return sum(1 + _count_tree(c) for c in children if c.get("text")) + \
        sum(_count_tree(c) for c in children if not c.get("text"))


def parse_hn(data: dict[str, Any], *, top: int, max_chars: int) -> tuple[int, str]:
    """(toplam yorum sayısı, ilk `top` üst düzey yorumun metni). Silinmiş yorumlar atlanır."""
    comments = []
    for child in (data.get("children") or []):
        text = htmlutil.one_line(htmlutil.strip_html(child.get("text")))
        if text:
            comments.append(f"- {child.get('author') or 'anonim'}: {text}")
        if len(comments) >= top:
            break
    return _count_tree(data), _join(comments, max_chars)


def parse_reddit(data: bytes, *, max_chars: int) -> tuple[int, str]:
    """Yorum akışından (yorum sayısı, metin). Akışın ilk girdisi gönderinin kendisidir, sayılmaz."""
    comments = []
    for entry in parse_feed_bytes(data).entries:
        if not str(entry.get("id") or "").startswith(REDDIT_COMMENT_PREFIX):
            continue
        text = htmlutil.one_line(htmlutil.strip_html(entry_content_html(entry)))
        if text:
            comments.append(f"- {(entry.get('author') or 'anonim').removeprefix('/u/')}: {text}")
    return len(comments), _join(comments, max_chars)


async def _load(ctx: RunContext, story_id: int, disc: Discussion) -> tuple[int, str]:
    """Yorumları çeker ve discussions tablosuna yazar. Çekilmişse yeniden çekmez."""
    conn, enrich = ctx.conn, ctx.cfg.settings.enrich
    row = conn.execute("SELECT comment_count, text FROM discussions WHERE story_id=? AND url=? "
                       "AND fetched_at IS NOT NULL", (story_id, disc.url)).fetchone()
    if row is not None:
        return int(row["comment_count"] or 0), row["text"] or ""
    response = await ctx.http.get(disc.fetch_url)
    if disc.platform == "hn":
        count, text = parse_hn(response.json(), top=enrich.community_hn_top, max_chars=enrich.community_max_chars)
    else:
        count, text = parse_reddit(response.content, max_chars=enrich.community_max_chars)
    conn.execute(
        "INSERT INTO discussions(story_id, platform, url, fetched_at, comment_count, text) VALUES(?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(story_id, url) DO UPDATE SET fetched_at=excluded.fetched_at, "
        "comment_count=excluded.comment_count, text=excluded.text",
        (story_id, disc.platform, disc.url, timeutil.iso(), count, text))
    return count, text


def _save(conn: sqlite3.Connection, story_id: int, disc: Discussion, count: int, text: str | None,
          tone: str | None = None) -> None:
    payload = {"platform": PLATFORM_LABELS[disc.platform], "url": disc.url, "count": count, "text": text, "tone": tone}
    conn.execute("UPDATE stories SET community=?, fake=MAX(fake, ?) WHERE id=?",
                 (json.dumps(payload, ensure_ascii=False), int(registry.fake_mode() and text is not None), story_id))


async def summarize(ctx: RunContext, story_ids: Sequence[int]) -> int:
    """"Mutlaka oku" haberlerinin topluluk özetleri. Yazılan satır sayısını döndürür.

    Sonucu yazılmış haber yeniden işlenmez. Bülten başına en çok community_reddit_max Reddit tartışması çekilir.
    """
    conn, enrich = ctx.conn, ctx.cfg.settings.enrich
    stories = repo_stories.get_many(conn, list(story_ids))
    written = 0
    for story_id in list(story_ids)[:enrich.community_max]:
        story = stories.get(story_id)
        if story is None or story["community"]:
            continue
        disc = find_discussion(repo_stories.items_of(conn, story_id))
        if disc is None:
            continue
        if disc.platform == "reddit":
            fetched = int(ctx.bulletin.stats.get("community_reddit", 0))
            if fetched >= enrich.community_reddit_max:
                continue
            repo_bulletins.update_stats(conn, ctx.bulletin, community_reddit=fetched + 1)
        try:
            count, text = await _load(ctx, story_id, disc)
        except Exception as exc:
            logger.warning("yorumlar çekilemedi (haber %s): %s", story_id, exc)
            continue
        if count < enrich.community_min_comments or not text:
            _save(conn, story_id, disc, count, None)          # az yorum: model çağrılmaz
            continue
        try:
            out = await run_task(conn, "community", {
                "baslik": story["title"], "platform": PLATFORM_LABELS[disc.platform],
                "yorum_sayisi": str(count), "yorumlar": text,
            }, bulletin_id=ctx.bulletin.id, cfg=ctx.cfg)
        except LLMError as exc:
            logger.warning("topluluk özeti yazılamadı (haber %s): %s", story_id, exc)
            if isinstance(exc, (BudgetExceeded, AuthError)):
                break
            continue
        text_out = out.topluluk if out.ton != "yetersiz" else None
        _save(conn, story_id, disc, count, text_out, out.ton)
        written += 1 if text_out else 0
    return written
