import hashlib

import httpx
import pytest

from haberajansi.db import repo_items, repo_stories
from haberajansi.pipeline import cluster, deepread
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_bytes
from tests.helpers import add_item, make_ctx, story_of

PAGES = {
    "https://simonwillison.net/2026/Oct/3/default-hard-budget-caps/": "page_simonwillison.html",
    "https://huggingface.co/blog/open-tts-leaderboard": "page_huggingface.html",
    "https://webrazzi.com/2026/10/05/gemini/": "page_webrazzi.html",
    "https://www.anthropic.com/news/claude-frontier-academy": "anthropic_page_news.html",
}
SHORT = "<html><head><title>Kısa not | Site</title></head><body><article><p>" + "Kısa bir not. " * 20 + "</p></article></body></html>"
# Paragraflar birbirinden farklı olmalı: ayıklayıcı yinelenen paragrafları atıyor.
LONG = "<html><body><article>" + "".join(
    "<p>" + " ".join(f"Paragraf {p} cümle {c} burada uzun uzun anlatılıyor." for c in range(25)) + "</p>"
    for p in range(40)) + "</article></body></html>"


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    requests = []

    def handler(request):
        url = str(request.url)
        requests.append(url)
        if url in PAGES:
            return httpx.Response(200, content=fixture_bytes(PAGES[url]))
        if "kisa" in url:
            return httpx.Response(200, text=SHORT)
        if "uzun" in url:
            return httpx.Response(200, text=LONG)
        if "bozuk" in url:
            return httpx.Response(200, text="<html><body><script>var x = 1;</script></body></html>")
        return httpx.Response(404)

    context = make_ctx(conn, cfg, clock, handler=handler)
    context.extras["requests"] = requests
    return context


def _story(ctx, url, source="techcrunch-ai", **kwargs):
    item = add_item(ctx.conn, source, hashlib.sha1(url.encode()).hexdigest(), url, **kwargs)
    cluster.attach_items(ctx)
    return item, story_of(ctx.conn, item)


async def test_recorded_pages_are_read_in_full(ctx, conn):
    stories = [_story(ctx, url) for url in PAGES]
    counts = await deepread.deep_read(ctx, [s for _, s in stories])
    assert counts == {"ok": 4}
    for item_id, story_id in stories:
        item = repo_items.get(conn, item_id)
        assert item["content_status"] == "ok" and len(item["content_text"]) > 2000
        text, status, truncated = deepread.story_text(conn, repo_stories.get(conn, story_id), 24000)
        assert (text, status, truncated) == (item["content_text"], "ok", False)
    assert "Gemini" in repo_items.get(conn, stories[2][0])["content_text"]


async def test_short_text_is_partial_and_failures(ctx, conn):
    short, short_story = _story(ctx, "https://ornek.dev/kisa")
    missing, missing_story = _story(ctx, "https://ornek.dev/yok")
    broken, broken_story = _story(ctx, "https://ornek.dev/bozuk")
    counts = await deepread.deep_read(ctx, [short_story, missing_story, broken_story])
    assert counts == {"partial": 1, "failed": 2}
    item = repo_items.get(conn, short)
    assert item["content_status"] == "partial" and 0 < len(item["content_text"]) < 1200
    assert repo_items.get(conn, missing)["content_status"] == "failed"
    assert repo_items.get(conn, broken)["content_text"] is None
    assert deepread.story_text(conn, repo_stories.get(conn, short_story), 24000)[1:] == ("partial", False)
    assert deepread.story_text(conn, repo_stories.get(conn, missing_story), 24000) == ("", "failed", False)


async def test_item_with_text_or_previous_attempt_is_not_fetched_again(ctx, conn):
    feed_text = "Akıştan gelen tam metin cümlesi. " * 60
    _, with_text = _story(ctx, "https://ornek.dev/akis", text=feed_text)
    _, failing = _story(ctx, "https://ornek.dev/yok")
    await deepread.deep_read(ctx, [with_text, failing])
    assert ctx.extras["requests"] == ["https://ornek.dev/yok"]
    await deepread.deep_read(ctx, [with_text, failing])
    assert ctx.extras["requests"] == ["https://ornek.dev/yok"]


async def test_cut_at_24000_chars(ctx, conn):
    item, story = _story(ctx, "https://ornek.dev/uzun")
    await deepread.deep_read(ctx, [story])
    row = repo_items.get(conn, item)
    assert row["content_status"] == "ok" and 19000 < len(row["content_text"]) <= 24000
    text, status, truncated = deepread.story_text(conn, repo_stories.get(conn, story), 24000)
    assert truncated and status == "ok" and len(text) <= 24000
    feed_item, feed_story = _story(ctx, "https://ornek.dev/akis-uzun", text="Çok uzun akış metni burada. " * 2000)
    text, _, truncated = deepread.story_text(conn, repo_stories.get(conn, feed_story), 24000)
    assert truncated and len(text) <= 24000 and len(repo_items.get(conn, feed_item)["content_text"]) > 24000


async def test_discussion_and_video_pages_are_not_fetched(ctx, conn):
    _, reddit = _story(ctx, "https://www.reddit.com/r/LocalLLaMA/comments/abc/x/", source="reddit-localllama")
    _, hn = _story(ctx, "https://news.ycombinator.com/item?id=77", source="hackernews")
    _, video = _story(ctx, "https://www.youtube.com/watch?v=bbbbbbbbbbb", source="yt-aiengineer", kind="video")
    assert await deepread.deep_read(ctx, [reddit, hn, video]) == {"none": 3}
    assert ctx.extras["requests"] == []


async def test_story_text_falls_back_to_another_item(ctx, conn):
    url = "https://ornek.dev/yok"
    official, story = _story(ctx, url, source="anthropic")
    add_item(conn, "simonwillison", "Aynı haber, blog yazısı", url + "?utm_source=x", text="Blog metni. " * 200)
    cluster.attach_items(ctx)
    await deepread.deep_read(ctx, [story])
    row = repo_stories.get(conn, story)
    assert row["canonical_item_id"] == official
    text, status, _ = deepread.story_text(conn, row, 24000)
    assert status == "ok" and text.startswith("Blog metni.")
