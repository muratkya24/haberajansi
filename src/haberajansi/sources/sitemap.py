"""Site haritası çekici (docs/03 bölüm 2.5). RSS'i olmayan siteler için (Anthropic)."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

from haberajansi import log, timeutil
from haberajansi.db.repo_sources import Source
from haberajansi.sources.base import FetchContext, FetchError, FetchResult, RawItem
from haberajansi.sources.http import HttpError
from haberajansi.sources.registry import register
from haberajansi.sources.rss import SNIPPET_CHARS
from haberajansi.text import extract, htmlutil

logger = log.get("sitemap")
_NS = re.compile(r"^\{[^}]+\}")


def parse_sitemap(data: bytes) -> list[tuple[str, datetime | None]]:
    """(adres, lastmod) çiftleri. lastmod yoksa None."""
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise FetchError("site haritası ayrıştırılamadı") from exc
    entries: list[tuple[str, datetime | None]] = []
    for node in root:
        if _NS.sub("", node.tag) != "url":
            continue
        fields = {_NS.sub("", child.tag): (child.text or "").strip() for child in node}
        if fields.get("loc"):
            entries.append((fields["loc"], timeutil.parse_iso(fields.get("lastmod"))))
    return entries


def slug_title(url: str) -> str:
    """Sayfası çekilmeyen adres için başlık: adresin son parçası."""
    slug = unquote(urlsplit(url).path.rstrip("/").split("/")[-1])
    words = slug.replace("-", " ").replace("_", " ").strip()
    return (words[:1].upper() + words[1:]) if words else url


@register("sitemap")
class SitemapFetcher:
    async def fetch(self, source: Source, ctx: FetchContext) -> FetchResult:
        response = await ctx.http.get(source.url, etag=source.etag, last_modified=source.last_modified)
        if response.not_modified:
            return FetchResult(not_modified=True)
        include = [str(p) for p in source.options.get("include", [])]
        known = ctx.known_ids(source)
        first_run = source.last_ok_at is None
        fresh: list[tuple[str, datetime]] = []
        items: list[RawItem] = []
        for url, lastmod in parse_sitemap(response.content):
            if url in known or lastmod is None or (include and not any(p in url for p in include)):
                continue
            if lastmod >= ctx.window_start:
                fresh.append((url, lastmod))
            elif first_run:
                # İlk çalıştırmada eski adreslerin sayfası çekilmez, arşive "geçmiş" olarak girer.
                items.append(RawItem(external_id=url, kind="article", url=url, title=slug_title(url),
                                     published_at=lastmod, backfill=True))
        pages = await asyncio.gather(*(self._page_item(ctx, url, lastmod) for url, lastmod in fresh))
        return FetchResult(items=list(pages) + items, etag=response.etag, last_modified=response.last_modified)

    async def _page_item(self, ctx: FetchContext, url: str, lastmod: datetime) -> RawItem:
        """Site haritasında başlık yoktur: sayfa çekilir, başlık ve metin oradan alınır."""
        item = RawItem(external_id=url, kind="article", url=url, title=slug_title(url), published_at=lastmod)
        try:
            page = await ctx.http.get(url)
        except HttpError as exc:
            logger.info("sayfa çekilemedi: %s (%s)", url, exc.reason)
            return item
        bulletin = ctx.settings.bulletin
        result = await extract.extract_article_async(page.text, url, partial_chars=bulletin.partial_content_chars,
                                                     max_chars=bulletin.deep_read_max_chars)
        if result.title:
            item.title = result.title
        if result.text:
            item.content_text = result.text
            item.snippet = htmlutil.truncate(htmlutil.one_line(result.text), SNIPPET_CHARS)
        return item
