import asyncio
from datetime import timedelta

import httpx

from haberajansi.db import repo_sources
from haberajansi.sources.base import FetchContext
from haberajansi.sources.http import HttpClient
from haberajansi.sources.reddit import RedditFetcher, comments_feed_url, listing_url, parse_listing
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_bytes


def test_listing_fields():
    items = parse_listing(fixture_bytes("reddit_localllama_top_day.xml"))
    assert len(items) == 25
    assert [i.extra["reddit_rank"] for i in items] == list(range(1, 26))
    assert all(i.kind == "post" and i.external_id.startswith("t3_") for i in items)
    assert all(i.discussion_url.startswith("https://www.reddit.com/r/LocalLLaMA/comments/") for i in items)
    assert all(i.snippet is None or len(i.snippet) <= 600 for i in items)
    assert items[0].extra["reddit_id"] == items[0].external_id[3:]


def test_link_post_and_text_post():
    items = parse_listing(fixture_bytes("reddit_localllama_top_day.xml"))
    external = [i for i in items if i.url != i.discussion_url]
    internal = [i for i in items if i.url == i.discussion_url]
    assert len(external) == 5 and len(internal) == 20
    assert all("reddit.com" not in i.url and "redd.it" not in i.url for i in external)
    # İlk gönderi i.redd.it görseline bağlanıyor: adres gönderinin kendisi kalır.
    assert items[0].url == items[0].discussion_url
    text_post = next(i for i in items if i.title.startswith("My qwen model hallucinated"))
    assert text_post.url == text_post.discussion_url and text_post.snippet.startswith("I'm using Qwen3.8-Flash-Next")
    assert "submitted by" not in text_post.snippet and "[link]" not in text_post.snippet


def test_urls():
    assert listing_url("LocalLLaMA", weekly=False) == "https://www.reddit.com/r/LocalLLaMA/top/.rss?t=day"
    assert listing_url("LocalLLaMA", weekly=True).endswith("?t=week")
    assert comments_feed_url("https://www.reddit.com/r/x/comments/abc/baslik/") == \
        "https://www.reddit.com/r/x/comments/abc/baslik/.rss"


async def _fetch_all(conn, cfg, clock, gap_hours):
    sync_sources(conn, cfg.sources)
    sources = [s for s in repo_sources.list_sources(conn) if s.kind == "reddit"]
    requested = []

    def handler(request):
        requested.append((str(request.url), clock.now()))
        return httpx.Response(200, content=fixture_bytes("reddit_localllama_top_day.xml"))

    async with HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler)) as http:
        ctx = FetchContext(http=http, settings=cfg.settings,
                           window_start=clock.now() - timedelta(hours=gap_hours), window_end=clock.now())
        results = await asyncio.gather(*(RedditFetcher().fetch(s, ctx) for s in sources))
    return requested, results


async def test_three_subreddits_share_one_queue(conn, cfg, clock):
    requested, results = await _fetch_all(conn, cfg, clock, gap_hours=24)
    assert len(requested) == 3 and all(len(r.items) == 25 for r in results)
    assert {u.split("/r/")[1].split("/")[0] for u, _ in requested} == {"LocalLLaMA", "MachineLearning", "AI_Agents"}
    assert all(u.endswith("?t=day") for u, _ in requested)
    times = [t for _, t in requested]
    assert all((b - a).total_seconds() >= 65 for a, b in zip(times, times[1:]))
    assert clock.sleeps == [65.0, 65.0]


async def test_weekly_listing_after_long_gap(conn, cfg, clock):
    requested, _ = await _fetch_all(conn, cfg, clock, gap_hours=37)
    assert all(u.endswith("?t=week") for u, _ in requested)
