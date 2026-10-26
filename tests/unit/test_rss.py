from datetime import UTC, datetime

import httpx
import pytest

from haberajansi.db import repo_items, repo_sources
from haberajansi.sources.base import FetchContext, FetchError
from haberajansi.sources.http import HttpClient
from haberajansi.sources.rss import RssFetcher, parse_feed
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_bytes


@pytest.fixture
def sources(conn, cfg):
    sync_sources(conn, cfg.sources)
    return lambda key: repo_sources.get_by_key(conn, key)


def test_article_fields(sources, cfg):
    items = parse_feed(fixture_bytes("feed_simonwillison.xml"), sources("simonwillison"), cfg.settings)
    assert len(items) == 30
    first = items[0]
    assert first.kind == "article"
    assert first.external_id.startswith("https://simonwillison.net/2026/")
    assert first.url == first.external_id.split("#")[0]
    assert first.title == "Qwen3.8 27B addition in words"
    assert isinstance(first.published_at, datetime) and first.published_at.tzinfo is UTC
    assert first.published_at.year == 2026
    assert all(i.snippet is None or len(i.snippet) <= 600 for i in items)
    assert "<" not in (first.snippet or "")


def test_full_text_feed_fills_content(sources, cfg, conn):
    source = sources("webrazzi-yz")
    items = parse_feed(fixture_bytes("feed_webrazzi.xml"), source, cfg.settings)
    assert items[0].content_html and items[0].author
    report = repo_items.insert_items(conn, source, items, partial_chars=cfg.settings.bulletin.partial_content_chars)
    rows = repo_items.get_many(conn, report.new_ids)
    assert len(rows) == 15
    full = [r for r in rows if r["content_status"] == "ok"]
    assert full and all(len(r["content_text"]) > 1200 and "<p>" not in r["content_text"] for r in full)
    assert all(r["content_text"] is None for r in rows if r["content_status"] == "none")
    assert all(r["lang"] == "tr" for r in rows)


def test_summary_only_feed_has_no_content(sources, cfg, conn):
    source = sources("openai-news")
    items = parse_feed(fixture_bytes("feed_openai.xml"), source, cfg.settings)
    report = repo_items.insert_items(conn, source, items[:5], partial_chars=1200)
    assert all(r["content_status"] == "none" for r in repo_items.get_many(conn, report.new_ids))


def test_feed_without_summary(sources, cfg):
    items = parse_feed(fixture_bytes("feed_huggingface.xml"), sources("huggingface-blog"), cfg.settings)
    assert len(items) > 100 and items[0].snippet is None and items[0].published_at


def test_release_feed(sources, cfg):
    items = parse_feed(fixture_bytes("feed_claude_code_releases.xml"), sources("claude-code-releases"), cfg.settings)
    assert all(i.kind == "release" for i in items)
    assert items[0].title == "Claude Code 2.1.289"
    assert items[0].url.endswith("/releases/tag/v2.1.289")
    assert items[0].published_at is not None            # yalnızca updated alanı var


def test_digest_feed(sources, cfg):
    items = parse_feed(fixture_bytes("feed_therundown.xml"), sources("therundown"), cfg.settings)
    assert len(items) == 50 and all(i.kind == "digest" for i in items)


def test_newsletter_links_are_kept(sources, cfg):
    items = parse_feed(fixture_bytes("feed_latentspace.xml"), sources("latentspace"), cfg.settings)
    assert items[0].kind == "article"                    # derleme değil, uzun yazı
    links = items[0].extra["links"]
    assert len(links) > 5 and all(url.startswith("http") for url, _ in links)


def test_discussion_url_from_comments(sources, cfg):
    items = parse_feed(fixture_bytes("feed_lobsters.xml"), sources("lobsters-ai"), cfg.settings)
    first = items[0]
    assert first.external_id.startswith("https://lobste.rs/s/")
    assert first.discussion_url.startswith("https://lobste.rs/s/")
    assert "extra" and "links" not in first.extra


def test_insert_is_idempotent(sources, cfg, conn):
    source = sources("simonwillison")
    items = parse_feed(fixture_bytes("feed_simonwillison.xml"), source, cfg.settings)
    first = repo_items.insert_items(conn, source, items, partial_chars=1200)
    second = repo_items.insert_items(conn, source, items, partial_chars=1200)
    assert len(first.new_ids) == 30 and second.new_ids == [] and second.updated_ids == []
    row = repo_items.get(conn, first.new_ids[0])
    assert row["url_canonical"] == row["url"].rstrip("/") and row["fetched_at"] and row["is_backfill"] == 0


def test_broken_feed_raises(sources, cfg):
    with pytest.raises(FetchError):
        parse_feed(b"<html><body>Bakimdayiz</body></html>", sources("simonwillison"), cfg.settings)


async def test_fetcher_conditional_request(sources, cfg, conn, clock):
    source = sources("lobsters-ai")
    conn.execute("UPDATE sources SET etag='\"e1\"' WHERE id=?", (source.id,))
    source = sources("lobsters-ai")
    seen = []

    def handler(request):
        seen.append(request.headers.get("if-none-match"))
        if request.headers.get("if-none-match") == '"e2"':
            return httpx.Response(304)
        return httpx.Response(200, content=fixture_bytes("feed_lobsters.xml"), headers={"etag": '"e2"'})

    async with HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler)) as http:
        ctx = FetchContext(http=http, settings=cfg.settings, window_start=clock.now(), window_end=clock.now())
        result = await RssFetcher().fetch(source, ctx)
        assert len(result.items) == 25 and result.etag == '"e2"' and not result.not_modified
        source.etag = '"e2"'
        again = await RssFetcher().fetch(source, ctx)
    assert again.not_modified and again.items == [] and seen == ['"e1"', '"e2"']


def test_release_title_uses_prerelease_tag(conn, cfg):
    from haberajansi.sources.rss import release_title
    sync_sources(conn, cfg.sources)
    source = repo_sources.get_by_key(conn, "claude-code-releases")
    base = "https://github.com/anthropics/claude-code/releases/tag/"
    # GitHub ön sürümün başlığına asıl sürümün adını yazabiliyor.
    assert release_title(source, "v0.40.0", base + "v0.40.0-rc3") == "Claude Code 0.40.0-rc3"
    assert release_title(source, "v0.40.0", base + "v0.40.0") == "Claude Code 0.40.0"
    assert release_title(source, "v0.40.0-rc4: MLX: version bump", base + "v0.40.0-rc4") == \
        "Claude Code 0.40.0-rc4: MLX: version bump"
    assert release_title(source, "v2.1.289") == "Claude Code 2.1.289"


TECHMEME_FEED = """<?xml version="1.0"?><rss version="2.0"><channel><title>Techmeme</title>
<item><title>Intel agrees to acquire quantum startup Classiq for $1B (Ian King/Bloomberg)</title>
<link>https://www.techmeme.com/261026/p46#a261026p46</link>
<description><![CDATA[<A HREF="https://www.bloomberg.com/news/articles/2026-10-26/intel-classiq"><IMG SRC="http://www.techmeme.com/261026/i46.jpg"></A>
<P><A HREF="https://www.techmeme.com/261026/p46#a261026p46" TITLE="Techmeme permalink">#</A> Ian King / Bloomberg:<BR>
Intel agrees to acquire quantum startup Classiq</P>]]></description>
<pubDate>Mon, 26 Oct 2026 17:10:00 -0400</pubDate><guid>https://www.techmeme.com/261026/p46#a261026p46</guid></item>
<item><title>Some headline without outside link (Techmeme)</title>
<link>https://www.techmeme.com/261026/p47#a261026p47</link><description>yalnızca metin</description>
<pubDate>Mon, 26 Oct 2026 17:20:00 -0400</pubDate></item>
</channel></rss>""".encode()


def test_aggregator_original_link_and_byline(sources, cfg):
    """Techmeme: haber asıl adresiyle kaydedilir, Techmeme sayfası tartışma bağlantısı olur, yazar notu atılır."""
    source = sources("techmeme")
    assert source.options == {"poll_hours": 3, "original_link": True, "strip_byline": True}
    first, second = parse_feed(TECHMEME_FEED, source, cfg.settings)
    assert first.title == "Intel agrees to acquire quantum startup Classiq for $1B"
    assert first.url == "https://www.bloomberg.com/news/articles/2026-10-26/intel-classiq"
    assert first.discussion_url == "https://www.techmeme.com/261026/p46#a261026p46"
    assert first.external_id == "https://www.techmeme.com/261026/p46#a261026p46"
    # Dış bağlantı yoksa akışın kendi bağlantısı kalır.
    assert second.url == "https://www.techmeme.com/261026/p47#a261026p47" and second.discussion_url is None
    assert second.title == "Some headline without outside link"
    # Seçenekler yalnızca açıkça verilen kaynakta çalışır.
    plain = parse_feed(TECHMEME_FEED, sources("theverge-ai"), cfg.settings)[0]
    assert plain.url.startswith("https://www.techmeme.com/") and plain.title.endswith("(Ian King/Bloomberg)")
