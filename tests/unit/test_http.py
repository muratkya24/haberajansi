import asyncio

import httpx
import pytest

from haberajansi.sources.http import HttpClient, HttpError, host_of


def make(cfg, handler, **kwargs):
    return HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler), **kwargs)


async def test_retry_after_500(cfg, clock):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(500 if len(calls) == 1 else 200, content=b"tamam")

    async with make(cfg, handler) as http:
        result = await http.get("https://example.com/feed")
    assert result.status == 200 and result.content == b"tamam"
    assert len(calls) == 2 and clock.sleeps == [1.0]
    assert calls[0].headers["user-agent"].startswith("Mozilla/5.0")


async def test_gives_up_after_retries(cfg, clock):
    calls = []

    def handler(request):
        calls.append(1)
        raise httpx.ConnectError("yok")

    async with make(cfg, handler) as http:
        with pytest.raises(HttpError) as exc:
            await http.get("https://example.com/feed")
    assert exc.value.status is None and len(calls) == 3      # ilk deneme + 2 yeniden deneme


async def test_404_is_not_retried(cfg, clock):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(404)

    async with make(cfg, handler) as http:
        with pytest.raises(HttpError) as exc:
            await http.get("https://example.com/yok")
    assert exc.value.status == 404 and len(calls) == 1 and clock.sleeps == []


async def test_conditional_request_304(cfg, clock):
    seen = {}

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(304, headers={"etag": '"abc"'})

    async with make(cfg, handler) as http:
        result = await http.get("https://example.com/feed", etag='"abc"',
                                last_modified="Mon, 05 Oct 2026 05:00:00 GMT")
    assert result.not_modified and result.status == 304
    assert seen["if-none-match"] == '"abc"' and seen["if-modified-since"].startswith("Mon, 05 Oct")


async def test_min_interval_single_queue(cfg, clock):
    times = []

    def handler(request):
        times.append(clock.now())
        return httpx.Response(200, content=b"x")

    async with make(cfg, handler) as http:
        # Aynı anda başlatılsalar bile tek sıradan geçerler.
        await asyncio.gather(http.get("https://www.reddit.com/r/a/top/.rss"),
                             http.get("https://www.reddit.com/r/b/top/.rss"),
                             http.get("https://old.reddit.com/r/c/top/.rss"))
        await http.get("https://example.com/")
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:3])]
    assert all(g >= 65 for g in gaps) and len(times) == 4
    assert clock.sleeps == [65.0, 65.0]                       # example.com beklemedi


async def test_429_waits_for_ratelimit_reset(cfg, clock):
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"x-ratelimit-reset": "20", "x-ratelimit-remaining": "0"})
        return httpx.Response(200, content=b"x")

    async with make(cfg, handler, min_intervals={}) as http:
        result = await http.get("https://www.reddit.com/r/a/top/.rss")
    assert result.status == 200 and clock.sleeps == [22.0]


async def test_429_retry_after_and_limit(cfg, clock):
    def handler(request):
        return httpx.Response(429, headers={"retry-after": "7"})

    async with make(cfg, handler) as http:
        with pytest.raises(HttpError) as exc:
            await http.get("https://example.com/")
    assert exc.value.status == 429 and clock.sleeps == [7.0, 7.0]


async def test_per_host_concurrency(cfg, clock):
    active = {"now": 0, "max": 0}

    async def handler(request):
        active["now"] += 1
        active["max"] = max(active["max"], active["now"])
        await asyncio.sleep(0.01)
        active["now"] -= 1
        return httpx.Response(200)

    async with make(cfg, handler) as http:
        await asyncio.gather(*(http.get(f"https://example.com/{i}") for i in range(6)))
    assert active["max"] == 2


def test_host_of():
    assert host_of("https://WWW.Example.com/a") == "example.com"
    assert host_of("https://old.reddit.com/r/x") == "old.reddit.com"
