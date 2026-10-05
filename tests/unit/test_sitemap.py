from datetime import UTC, datetime

import httpx
import pytest

from haberajansi.db import repo_sources
from haberajansi.sources.base import FetchContext, FetchError
from haberajansi.sources.http import HttpClient
from haberajansi.sources.sitemap import SitemapFetcher, parse_sitemap, slug_title
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_bytes

NEWS1 = "https://www.anthropic.com/news/claude-frontier-academy"      # lastmod 2026-10-02
NEWS2 = "https://www.anthropic.com/news/barclays-scales-claude"       # lastmod 2026-10-01
NEWS3 = "https://www.anthropic.com/news/life-sciences-verification-program"   # lastmod 2026-09-30


def test_parse_sitemap():
    entries = dict(parse_sitemap(fixture_bytes("anthropic_sitemap.xml")))
    assert len(entries) == 544
    assert entries[NEWS1] == datetime(2026, 10, 2, 17, 12, 50, tzinfo=UTC)
    assert entries["https://www.anthropic.com/"] is None
    with pytest.raises(FetchError):
        parse_sitemap(b"<html>bakim")


def test_slug_title():
    assert slug_title("https://www.anthropic.com/news/claude-frontier-academy") == "Claude frontier academy"


async def _run(conn, cfg, clock, *, window_start, last_ok=None, known=frozenset(), fail_pages=False):
    sync_sources(conn, cfg.sources)
    if last_ok:
        conn.execute("UPDATE sources SET last_ok_at=? WHERE key='anthropic'", (last_ok,))
    source = repo_sources.get_by_key(conn, "anthropic")
    pages = []

    def handler(request):
        url = str(request.url)
        if url.endswith("sitemap.xml"):
            return httpx.Response(200, content=fixture_bytes("anthropic_sitemap.xml"))
        pages.append(url)
        if fail_pages:
            return httpx.Response(404)
        name = "anthropic_page_news.html" if url == NEWS1 else "anthropic_page_news2.html"
        return httpx.Response(200, content=fixture_bytes(name))

    async with HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler)) as http:
        ctx = FetchContext(http=http, settings=cfg.settings, window_start=window_start, window_end=clock.now(),
                           known_ids=lambda s: set(known))
        result = await SitemapFetcher().fetch(source, ctx)
    return result, pages


async def test_only_matching_urls_inside_window(conn, cfg, clock):
    window_start = datetime(2026, 10, 1, 0, 0, tzinfo=UTC)
    result, pages = await _run(conn, cfg, clock, window_start=window_start, last_ok="2026-10-01T00:00:00Z")
    assert sorted(pages) == sorted([NEWS1, NEWS2])
    assert sorted(i.url for i in result.items) == sorted([NEWS1, NEWS2])
    assert all("/news/" in i.url or "/engineering/" in i.url for i in result.items)
    assert all(i.kind == "article" and i.external_id == i.url and not i.backfill for i in result.items)


async def test_title_and_text_come_from_page(conn, cfg, clock):
    window_start = datetime(2026, 10, 1, 0, 0, tzinfo=UTC)
    result, _ = await _run(conn, cfg, clock, window_start=window_start, last_ok="2026-10-01T00:00:00Z")
    item = next(i for i in result.items if i.url == NEWS2)
    assert item.title.startswith("Barclays scales Claude")
    assert len(item.content_text) > 3000 and len(item.snippet) <= 600
    assert item.published_at == datetime(2026, 10, 1, 9, 16, 50, tzinfo=UTC)


async def test_first_run_does_not_fetch_old_pages(conn, cfg, clock):
    window_start = datetime(2026, 10, 3, 5, 30, tzinfo=UTC)           # son 48 saat: hiç yeni adres yok
    result, pages = await _run(conn, cfg, clock, window_start=window_start)
    assert pages == []
    assert len(result.items) == 287 and all(i.backfill and i.content_text is None for i in result.items)
    old = next(i for i in result.items if i.url == NEWS1)
    assert old.title == "Claude frontier academy" and old.published_at is not None


async def test_first_run_fetches_recent_and_backfills_rest(conn, cfg, clock):
    window_start = datetime(2026, 10, 2, 0, 0, tzinfo=UTC)
    result, pages = await _run(conn, cfg, clock, window_start=window_start)
    assert pages == [NEWS1]
    assert [i.url for i in result.items if not i.backfill] == [NEWS1]
    assert sum(i.backfill for i in result.items) == 286


async def test_later_runs_skip_known_and_old(conn, cfg, clock):
    window_start = datetime(2026, 9, 30, 0, 0, tzinfo=UTC)
    result, pages = await _run(conn, cfg, clock, window_start=window_start, last_ok="2026-10-04T00:00:00Z",
                               known={NEWS1, NEWS3})
    assert pages == [NEWS2] and [i.url for i in result.items] == [NEWS2]


async def test_page_failure_keeps_item_with_slug_title(conn, cfg, clock):
    window_start = datetime(2026, 10, 2, 0, 0, tzinfo=UTC)
    result, _ = await _run(conn, cfg, clock, window_start=window_start, last_ok="2026-10-01T00:00:00Z",
                           fail_pages=True)
    assert len(result.items) == 1
    assert result.items[0].title == "Claude frontier academy" and result.items[0].content_text is None
