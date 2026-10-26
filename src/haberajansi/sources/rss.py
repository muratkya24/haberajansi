"""RSS ve Atom çekici (docs/03 bölüm 2.1)."""
from __future__ import annotations

import calendar
import re
from datetime import UTC, datetime
from typing import Any

import feedparser

from haberajansi.config import Settings
from haberajansi.db.repo_sources import Source
from haberajansi.sources.base import FetchContext, FetchError, FetchResult, RawItem
from haberajansi.sources.registry import register
from haberajansi.text import htmlutil, urls

SNIPPET_CHARS = 600
MAX_LINKS = 150
_VERSION = re.compile(r"^v(?=\d)")
_RELEASE_SUFFIX = " sürümleri"
_RELEASE_TAG = re.compile(r"/releases/tag/([^/?#]+)$")
_PRERELEASE = re.compile(r"\d[-.]?(rc|alpha|beta|preview|pre|dev)[-.]?\d*$", re.I)
# Başlık sonundaki yazar ve yayın notu: "... (Anna Tong/Forbes)" ya da "... (Bloomberg)".
_BYLINE = re.compile(r"\s*\([^()]{2,80}\)$")


def entry_datetime(entry: Any) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    try:
        return datetime.fromtimestamp(calendar.timegm(parsed), UTC)
    except (ValueError, OverflowError):
        return None


def entry_content_html(entry: Any) -> str | None:
    content = entry.get("content")
    if content:
        value = content[0].get("value")
        if value:
            return value
    return None


def parse_feed_bytes(data: bytes) -> Any:
    """feedparser sonucu. Akış bozuksa ve hiç girdi yoksa FetchError."""
    parsed = feedparser.parse(data)
    if not parsed.entries and (parsed.bozo or not parsed.version):
        raise FetchError("akış ayrıştırılamadı")
    return parsed


def release_title(source: Source, entry_title: str, link: str = "") -> str:
    """"v2.1.289" → "Claude Code 2.1.289": depo adı ve sürüm."""
    # GitHub ön sürümlerin başlığına asıl sürümün adını yazabiliyor ("v0.40.0-rc3" etiketi, "v0.40.0" başlığı).
    tag = _RELEASE_TAG.search(link)
    if tag and _PRERELEASE.search(tag.group(1)) and tag.group(1).lstrip("v") not in entry_title:
        entry_title = tag.group(1)
    label = source.name.removesuffix(_RELEASE_SUFFIX).strip()
    if not label or label == source.name and source.options.get("repo"):
        label = str(source.options.get("repo", source.name)).split("/")[-1]
    version = _VERSION.sub("", entry_title.strip())
    if label.lower() in version.lower():
        return version
    return f"{label} {version}"


def original_link(summary_html: str | None, link: str) -> str | None:
    """Özetteki ilk dış bağlantı: toplayıcı akışlarda (Techmeme) haberin asıl adresi."""
    own = urls.site_key(link)
    for url, _text in htmlutil.extract_links(summary_html, link):
        if url.startswith("http") and urls.site_key(url) not in ("", own):
            return url
    return None


def parse_feed(data: bytes, source: Source, settings: Settings) -> list[RawItem]:
    parsed = parse_feed_bytes(data)
    is_release = bool(source.options.get("release"))
    is_digest = bool(source.options.get("digest"))
    kind = "release" if is_release else "digest" if is_digest else "article"
    items: list[RawItem] = []
    for entry in parsed.entries:
        link = (entry.get("link") or "").strip()
        title = htmlutil.clean_title(entry.get("title"))
        if not link or not title:
            continue
        content_html = entry_content_html(entry)
        summary_text = htmlutil.strip_html(entry.get("summary") or content_html)
        discussion = None
        if source.options.get("original_link"):
            # Toplayıcının kendi sayfası tartışma bağlantısı olur, haber asıl adresiyle kaydedilir.
            original = original_link(entry.get("summary"), link)
            if original:
                link, discussion = original, link
        if source.options.get("strip_byline"):
            title = _BYLINE.sub("", title) or title
        extra: dict[str, Any] = {}
        if content_html and source.category == "bulten":
            # Bülten içeriğindeki bağlantılar: ayıklama doğrulaması ve keşif için.
            links = htmlutil.extract_links(content_html, link)[:MAX_LINKS]
            if links:
                extra["links"] = [[url, text[:80]] for url, text in links]
        comments = (entry.get("comments") or "").strip()
        items.append(RawItem(
            external_id=(entry.get("id") or link).strip(),
            kind=kind,
            url=link,
            title=release_title(source, title, link) if is_release else title,
            author=htmlutil.clean_title(entry.get("author")) or None,
            published_at=entry_datetime(entry),
            snippet=htmlutil.truncate(htmlutil.one_line(summary_text), SNIPPET_CHARS) or None,
            content_html=content_html,
            discussion_url=discussion or (comments if comments and comments != link else None),
            extra=extra,
        ))
    return items


@register("rss")
class RssFetcher:
    async def fetch(self, source: Source, ctx: FetchContext) -> FetchResult:
        response = await ctx.http.get(source.url, etag=source.etag, last_modified=source.last_modified)
        if response.not_modified:
            return FetchResult(not_modified=True)
        return FetchResult(items=parse_feed(response.content, source, ctx.settings),
                           etag=response.etag, last_modified=response.last_modified)
