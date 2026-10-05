"""YouTube kanal çekici (docs/03 bölüm 2.4). Kanal akışı en çok 15 video döndürür."""
from __future__ import annotations

from haberajansi.db.repo_sources import Source
from haberajansi.sources.base import FetchContext, FetchResult, RawItem
from haberajansi.sources.registry import register
from haberajansi.sources.rss import SNIPPET_CHARS, entry_datetime, parse_feed_bytes
from haberajansi.text import htmlutil, urls


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def feed_url(channel_id: str) -> str:
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"


def parse_channel_feed(data: bytes) -> list[RawItem]:
    items: list[RawItem] = []
    for entry in parse_feed_bytes(data).entries:
        link = (entry.get("link") or "").strip()
        if "/shorts/" in link:
            continue
        video_id = (entry.get("yt_videoid") or urls.youtube_video_id(link) or "").strip()
        title = htmlutil.clean_title(entry.get("title"))
        if not video_id or not title:
            continue
        description = entry.get("media_description") or entry.get("summary") or ""
        items.append(RawItem(
            external_id=video_id,
            kind="video",
            url=watch_url(video_id),
            title=title,
            author=(entry.get("author") or "").strip() or None,
            published_at=entry_datetime(entry),
            snippet=htmlutil.truncate(htmlutil.one_line(description), SNIPPET_CHARS) or None,
            # Süre akışta yok; altyazı çekilirken son zaman damgasından hesaplanır.
            extra={"video_id": video_id, "channel_id": entry.get("yt_channelid")},
        ))
    return items


@register("youtube")
class YouTubeFetcher:
    async def fetch(self, source: Source, ctx: FetchContext) -> FetchResult:
        channel_id = source.options.get("channel_id")
        url = feed_url(channel_id) if channel_id else source.url
        response = await ctx.http.get(url, etag=source.etag, last_modified=source.last_modified)
        if response.not_modified:
            return FetchResult(not_modified=True)
        return FetchResult(items=parse_channel_feed(response.content),
                           etag=response.etag, last_modified=response.last_modified)
