"""Tam metin okuma: üst kademe haberlerinin sayfası çekilir ve metni ayıklanır (docs/01 Ö5)."""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from haberajansi import log
from haberajansi.db import repo_items, repo_stories
from haberajansi.pipeline.run import RunContext
from haberajansi.sources.http import HttpError
from haberajansi.text import extract, urls

logger = log.get("deepread")

# Sayfası yazı olmayan ya da çekilmemesi gereken adresler (Reddit hız sınırı, tartışma ve video sayfaları).
_NO_FETCH_HOSTS = ("news.ycombinator.com",)


def fetchable(url: str) -> bool:
    return not (urls.is_reddit(url) or urls.is_youtube(url) or urls.host_of(url) in _NO_FETCH_HOSTS)


async def read_item(ctx: RunContext, item: sqlite3.Row) -> str:
    """Maddenin tam metnini hazırlar ve durumunu döndürür. Metni olan ya da denenmiş madde yeniden çekilmez."""
    bulletin = ctx.cfg.settings.bulletin
    if item["content_status"] != "none":
        return item["content_status"]
    if item["kind"] == "video" or not fetchable(item["url"]):
        return "none"
    try:
        page = await ctx.http.get(item["url"])
    except HttpError as exc:
        logger.info("sayfa çekilemedi: %s (%s)", item["url"], exc.reason)
        repo_items.set_content(ctx.conn, item["id"], None, "failed")
        return "failed"
    extracted = await extract.extract_article_async(page.text, item["url"], partial_chars=bulletin.partial_content_chars,
                                                    max_chars=bulletin.deep_read_max_chars)
    repo_items.set_content(ctx.conn, item["id"], extracted.text or None, extracted.status)
    if extracted.truncated:
        extra = repo_items.extra_of(item)
        extra["content_truncated"] = True
        repo_items.set_extra(ctx.conn, item["id"], extra)
    return extracted.status


async def deep_read(ctx: RunContext, story_ids: Sequence[int]) -> dict[str, int]:
    """Haberlerin ana maddelerini okur. Durum başına sayıları döndürür."""
    counts: dict[str, int] = {}
    stories = repo_stories.get_many(ctx.conn, list(story_ids))
    for story_id in story_ids:
        story = stories.get(story_id)
        item = repo_items.get(ctx.conn, story["canonical_item_id"]) if story else None
        if item is None:
            continue
        try:
            status = await read_item(ctx, item)
        except Exception:  # tek sayfanın hatası diğerlerini durdurmaz
            logger.exception("sayfa okunamadı: %s", item["url"])
            repo_items.set_content(ctx.conn, item["id"], None, "failed")
            status = "failed"
        counts[status] = counts.get(status, 0) + 1
    return counts


def story_text(conn: sqlite3.Connection, story: sqlite3.Row, max_chars: int) -> tuple[str, str, bool]:
    """Haberin okunabilen en iyi metni: (metin, durum, kesildi mi).

    Önce ana madde; onun metni yoksa aynı haberin metni tam olan başka bir maddesi.
    """
    items = repo_stories.items_of(conn, story["id"])
    main = next((i for i in items if i["id"] == story["canonical_item_id"]), None)
    full = [i for i in items if i["content_status"] == "ok" and i["content_text"]]
    partial = [i for i in items if i["content_status"] == "partial" and i["content_text"]]
    if main is not None and main in full:
        chosen = main
    elif full:
        chosen = max(full, key=lambda i: len(i["content_text"]))
    elif main is not None and main in partial:
        chosen = main
    elif partial:
        chosen = max(partial, key=lambda i: len(i["content_text"]))
    else:
        return "", (main["content_status"] if main is not None else "none"), False
    text, cut = extract._cut(chosen["content_text"], max_chars)
    truncated = cut or bool(repo_items.extra_of(chosen).get("content_truncated"))
    return text, chosen["content_status"], truncated
