"""Reddit topluluk çekici (docs/03 bölüm 2.2). Anahtarsız RSS; .json uç noktası kullanılmaz."""
from __future__ import annotations

import html
import re
from datetime import timedelta

from haberajansi.db.repo_sources import Source
from haberajansi.sources.base import FetchContext, FetchResult, RawItem
from haberajansi.sources.registry import register
from haberajansi.sources.rss import SNIPPET_CHARS, entry_content_html, entry_datetime, parse_feed_bytes
from haberajansi.text import htmlutil, urls

_LINK = re.compile(r'<a href="([^"]+)">\[link\]</a>')
_BODY = re.compile(r"<!-- SC_OFF -->(.*?)<!-- SC_ON -->", re.S)


def listing_url(subreddit: str, *, weekly: bool) -> str:
    return f"https://www.reddit.com/r/{subreddit}/top/.rss?t={'week' if weekly else 'day'}"


def comments_feed_url(post_url: str) -> str:
    """Gönderinin yorum akışı (Ö7). Aynı tek sıradan çekilir."""
    return post_url.rstrip("/") + "/.rss"


def parse_listing(data: bytes) -> list[RawItem]:
    items: list[RawItem] = []
    for rank, entry in enumerate(parse_feed_bytes(data).entries, 1):
        post_url = (entry.get("link") or "").strip()
        title = htmlutil.clean_title(entry.get("title"))
        if not post_url or not title:
            continue
        content = entry_content_html(entry) or ""
        match = _LINK.search(content)
        linked = html.unescape(match.group(1)).strip() if match else post_url
        # i.redd.it ve v.redd.it gibi Reddit medya adresleri dış bağlantı sayılmaz.
        external = linked.startswith("http") and not urls.is_reddit(linked)
        body = _BODY.search(content)
        snippet = htmlutil.one_line(htmlutil.strip_html(body.group(1))) if body else ""
        items.append(RawItem(
            external_id=(entry.get("id") or post_url).strip(),
            kind="post",
            url=linked if external else post_url,
            title=title,
            author=(entry.get("author") or "").strip() or None,
            published_at=entry_datetime(entry),
            snippet=htmlutil.truncate(snippet, SNIPPET_CHARS) or None,
            discussion_url=post_url,
            extra={"reddit_rank": rank, "reddit_id": (entry.get("id") or "").removeprefix("t3_")},
        ))
    return items


@register("reddit")
class RedditFetcher:
    async def fetch(self, source: Source, ctx: FetchContext) -> FetchResult:
        subreddit = source.options.get("subreddit") or source.url.rstrip("/").split("/")[-1]
        gap = ctx.window_end - ctx.window_start
        weekly = gap > timedelta(hours=ctx.settings.fetch.reddit_gap_switch_hours)
        # Koşullu istek yapılmaz: sıra her çekimde değişir.
        response = await ctx.http.get(listing_url(subreddit, weekly=weekly))
        return FetchResult(items=parse_listing(response.content))
