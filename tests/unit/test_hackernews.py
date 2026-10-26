import json

import httpx
import pytest

from haberajansi.db import repo_items, repo_sources
from haberajansi.sources.base import FetchContext, FetchError
from haberajansi.sources.hackernews import HackerNewsFetcher, parse_search, passes_prefilter
from haberajansi.sources.http import HttpClient
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_text

POSITIVE = [
    "Show HN: I built an AI that reviews pull requests",
    "Why A.I. progress is slower than you think",
    "Running LLMs on a Raspberry Pi",
    "Claude can now use your terminal",
    "Fine-tuning small models for function calling",
    "RAG is dead, long live retrieval",
    "A visual guide to vector databases",
    "NVIDIA announces new GPUs for inference",
    "Prompt injection attacks against coding agents",
    "Ollama 1.0 released",
    "Hugging Face acquires another startup",
    "Diffusion transformers explained",
]
NEGATIVE = [
    "Improper redaction reveals Google Data Center water usage",
    "The history of the Unix pipe",
    "Ask HN: What are you reading this week?",
    "Rust 2.0 roadmap",
    "A walk through the Paris catacombs",
    "Postgres 19 released",
    "Why I still use Vim",
    "Maine lobster prices fall again",
    "How we cut our AWS bill in half",
    "The plain truth about remote work",
    "Sailing around the world with a sextant",
    "Explain like I'm five: said the painter",
]


@pytest.mark.parametrize("title", POSITIVE)
def test_prefilter_accepts(title):
    assert passes_prefilter(title, "https://example.com/x")


@pytest.mark.parametrize("title", NEGATIVE)
def test_prefilter_rejects(title):
    assert not passes_prefilter(title, "https://example.com/x")


def test_prefilter_followed_site():
    followed = frozenset({"simonwillison.net", "github.com/anthropics"})
    assert passes_prefilter("Notes from last week", "https://simonwillison.net/2026/Oct/1/notes/", followed)
    assert passes_prefilter("v2.2", "https://github.com/anthropics/claude-code/releases", followed)
    assert not passes_prefilter("Notes from last week", "https://github.com/torvalds/linux", followed)
    assert not passes_prefilter("Notes from last week", None, followed)


def test_prefilter_lets_big_tech_stories_in():
    """Yapay zekâyla ilgisi olmayan teknoloji haberi yalnızca yüksek puanla alınır (27 Ekim 2026)."""
    title, url = "PHP security release fixes remote code execution", "https://www.php.net/x"
    assert not passes_prefilter(title, url, points=149, general_min=150)
    assert passes_prefilter(title, url, points=150, general_min=150)
    assert not passes_prefilter(title, url, points=10_000)                 # eşik verilmezse eski davranış
    payload = {"hits": [{"objectID": "1", "title": title, "url": url, "points": 400},
                        {"objectID": "2", "title": "Show HN: My weekend garden app", "url": "https://a.dev", "points": 40}]}
    assert [i.external_id for i in parse_search(payload, general_min=150)] == ["1"]


def test_parse_search_fields():
    payload = json.loads(fixture_text("hn_search.json"))
    items = parse_search(payload)
    assert 5 <= len(items) < len(payload["hits"])
    for item in items:
        assert item.kind == "post" and item.external_id.isdigit()
        assert item.discussion_url == f"https://news.ycombinator.com/item?id={item.external_id}"
        assert item.extra["hn_points"] >= 30 and item.extra["hn_id"] == int(item.external_id)
        assert item.published_at is not None and item.url.startswith("http")


def test_story_without_url_uses_discussion():
    items = parse_search({"hits": [{"objectID": "42", "title": "Ask HN: Best local LLMs?", "url": None,
                                    "points": 80, "num_comments": 12, "created_at": "2026-10-05T01:00:00Z"}]})
    assert items[0].url == "https://news.ycombinator.com/item?id=42"


async def test_refetch_updates_points_without_duplicates(conn, cfg, clock):
    sync_sources(conn, cfg.sources)
    source = repo_sources.get_by_key(conn, "hackernews")
    hit = {"objectID": "777", "title": "New open LLM beats the benchmarks", "url": "https://example.com/llm",
           "points": 45, "num_comments": 10, "created_at": "2026-10-05T01:00:00Z", "author": "pg"}
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"hits": [hit]})

    async with HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler)) as http:
        ctx = FetchContext(http=http, settings=cfg.settings, window_start=clock.now(), window_end=clock.now())
        first = await HackerNewsFetcher().fetch(source, ctx)
        report1 = repo_items.insert_items(conn, source, first.items, partial_chars=1200)
        hit.update(points=310, num_comments=140)
        second = await HackerNewsFetcher().fetch(source, ctx)
        report2 = repo_items.insert_items(conn, source, second.items, partial_chars=1200)

    assert len(report1.new_ids) == 1 and report2.new_ids == [] and report2.updated_ids == report1.new_ids
    assert conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 1
    extra = repo_items.extra_of(repo_items.get(conn, report1.new_ids[0]))
    assert extra["hn_points"] == 310 and extra["hn_comments"] == 140
    params = dict(requests[0].url.params)
    since = int(clock.now().timestamp()) - 48 * 3600
    assert params["tags"] == "story" and params["numericFilters"] == f"created_at_i>{since},points>=30"
    assert params["hitsPerPage"] == "200"


async def test_invalid_payload(conn, cfg, clock):
    sync_sources(conn, cfg.sources)
    source = repo_sources.get_by_key(conn, "hackernews")
    async with HttpClient(cfg.settings.fetch,
                          transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"<html>"))) as http:
        ctx = FetchContext(http=http, settings=cfg.settings, window_start=clock.now(), window_end=clock.now())
        with pytest.raises(FetchError):
            await HackerNewsFetcher().fetch(source, ctx)
