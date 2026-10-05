"""Ortak HTTP istemcisi: sınırlar, yeniden deneme, koşullu istek, ana makine başına en az aralık."""
from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx

from haberajansi import log, timeutil
from haberajansi.config import FetchSettings

logger = log.get("http")

RATE_LIMIT_RETRIES = 2
RATE_LIMIT_DEFAULT_WAIT_S = 30.0
RATE_LIMIT_RESET_MARGIN_S = 2.0
BACKOFF_S = (1.0, 3.0, 6.0)


class HttpError(Exception):
    """İstek başarısız: durum kodu 4xx/5xx ya da ağ hatası (status None)."""

    def __init__(self, url: str, status: int | None, reason: str) -> None:
        super().__init__(f"{reason} ({url})")
        self.url, self.status, self.reason = url, status, reason


@dataclass
class HttpResult:
    url: str                      # yönlendirmelerden sonraki son adres
    status: int
    content: bytes
    headers: Mapping[str, str]
    encoding: str | None = None

    @property
    def not_modified(self) -> bool:
        return self.status == 304

    @property
    def text(self) -> str:
        return self.content.decode(self.encoding or "utf-8", errors="replace")

    def json(self) -> Any:
        """Gövdeyi JSON olarak çözer. Geçersizse ValueError."""
        return json.loads(self.content)

    @property
    def etag(self) -> str | None:
        return self.headers.get("etag")

    @property
    def last_modified(self) -> str | None:
        return self.headers.get("last-modified")


def host_of(url: str) -> str:
    host = httpx.URL(url).host.lower()
    return host[4:] if host.startswith("www.") else host


class HttpClient:
    """Bütün kaynak istekleri bu sınıftan geçer."""

    def __init__(self, settings: FetchSettings, *, transport: httpx.AsyncBaseTransport | None = None,
                 min_intervals: Mapping[str, float] | None = None) -> None:
        self._settings = settings
        self._client = httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent, "Accept-Language": "en,tr;q=0.8"},
            timeout=httpx.Timeout(settings.timeout_s),
            limits=httpx.Limits(max_connections=settings.concurrency,
                                max_keepalive_connections=settings.concurrency),
            follow_redirects=True,
            transport=transport,
        )
        self._global = asyncio.Semaphore(settings.concurrency)
        self._per_host: dict[str, asyncio.Semaphore] = {}
        # En az aralık isteyen ana makineler tek sıradan geçer (Reddit).
        self._min_intervals = dict(min_intervals if min_intervals is not None
                                   else {"reddit.com": settings.reddit_min_interval_s})
        self._queues: dict[str, asyncio.Lock] = {}
        self._last_request: dict[str, datetime] = {}

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> HttpClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    def _interval_key(self, host: str) -> str | None:
        for key in self._min_intervals:
            if host == key or host.endswith("." + key):
                return key
        return None

    async def get(self, url: str, *, params: Mapping[str, Any] | None = None,
                  headers: Mapping[str, str] | None = None, etag: str | None = None,
                  last_modified: str | None = None) -> HttpResult:
        """GET isteği. 2xx ve 304 sonuç döndürür, diğer durumlar HttpError fırlatır."""
        request_headers = dict(headers or {})
        if etag:
            request_headers["If-None-Match"] = etag
        if last_modified:
            request_headers["If-Modified-Since"] = last_modified
        host = host_of(url)
        key = self._interval_key(host)
        if key is None:
            return await self._get_with_retries(url, host, params, request_headers)
        async with self._queues.setdefault(key, asyncio.Lock()):
            return await self._get_with_retries(url, host, params, request_headers, interval_key=key)

    async def _wait_interval(self, key: str) -> None:
        last = self._last_request.get(key)
        if last is not None:
            elapsed = (timeutil.now() - last).total_seconds()
            await timeutil.sleep(self._min_intervals[key] - elapsed)

    async def _get_with_retries(self, url: str, host: str, params: Mapping[str, Any] | None,
                                headers: dict[str, str], interval_key: str | None = None) -> HttpResult:
        failures = 0
        rate_limited = 0
        while True:
            if interval_key:
                await self._wait_interval(interval_key)
            try:
                async with self._global, self._per_host.setdefault(
                        host, asyncio.Semaphore(self._settings.per_host)):
                    response = await self._client.get(url, params=params, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                reason = "zaman aşımı" if isinstance(exc, httpx.TimeoutException) else "bağlantı hatası"
                response, error = None, HttpError(url, None, f"{reason}: {type(exc).__name__}")
            finally:
                if interval_key:
                    self._last_request[interval_key] = timeutil.now()

            if response is not None:
                status = response.status_code
                if status < 300 or status == 304:
                    return HttpResult(str(response.url), status, response.content,
                                      response.headers, response.encoding)
                if status == 429:
                    if rate_limited >= RATE_LIMIT_RETRIES:
                        raise HttpError(url, 429, "hız sınırı (429)")
                    rate_limited += 1
                    wait = _rate_limit_wait(response.headers)
                    logger.info("429 %s, %.0f sn bekleniyor", host, wait)
                    await timeutil.sleep(wait)
                    continue
                if status < 500:
                    raise HttpError(url, status, f"HTTP {status}")
                error = HttpError(url, status, f"HTTP {status}")

            if failures >= self._settings.retries:
                raise error
            await timeutil.sleep(BACKOFF_S[min(failures, len(BACKOFF_S) - 1)])
            failures += 1


def _rate_limit_wait(headers: Mapping[str, str]) -> float:
    """429 yanıtında sunucunun bildirdiği süre. Yoksa 30 saniye."""
    retry_after = _to_float(headers.get("retry-after"))
    if retry_after is not None:
        return retry_after
    reset = _to_float(headers.get("x-ratelimit-reset"))
    if reset is not None:
        return reset + RATE_LIMIT_RESET_MARGIN_S
    return RATE_LIMIT_DEFAULT_WAIT_S


def _to_float(value: str | None) -> float | None:
    try:
        return max(0.0, float(value)) if value is not None else None
    except ValueError:
        return None
