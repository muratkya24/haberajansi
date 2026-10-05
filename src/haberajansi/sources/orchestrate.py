"""Kaynakların eşzamanlı çekimi, maddelerin yazılması ve sağlık kaydı."""
from __future__ import annotations

import asyncio
import sqlite3
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from haberajansi import db, log, timeutil
from haberajansi.bot import render
from haberajansi.config import Config
from haberajansi.db import repo_items, repo_sources
from haberajansi.db.repo_sources import Source
from haberajansi.pipeline.window import Window
from haberajansi.sources import health, mentions, registry
from haberajansi.sources.base import FetchContext, FetchError, FetchResult, RawItem
from haberajansi.sources.http import HttpClient, HttpError
from haberajansi.text import urls

logger = log.get("fetch")

OK, NOT_MODIFIED, FAILED, SKIPPED = "ok", "not_modified", "failed", "skipped"
# Sitesi "takip ediliyor" sayılan kaynak türleri. Toplayıcılar (Reddit, Hacker News, YouTube) dahil değil.
SITE_KINDS = ("rss", "sitemap")


@dataclass
class SourceOutcome:
    source: Source
    status: str                                    # ok|not_modified|failed|skipped
    item_count: int = 0
    new_ids: list[int] = field(default_factory=list)
    updated_ids: list[int] = field(default_factory=list)
    backfill: int = 0
    mentions: int = 0
    newest: datetime | None = None
    duration_s: float = 0.0
    error: str | None = None

    @property
    def succeeded(self) -> bool:
        return self.status in (OK, NOT_MODIFIED)


@dataclass
class FetchReport:
    outcomes: list[SourceOutcome] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)

    @property
    def new_item_ids(self) -> list[int]:
        return [i for o in self.outcomes for i in o.new_ids]

    @property
    def failed(self) -> list[SourceOutcome]:
        return [o for o in self.outcomes if o.status == FAILED]

    @property
    def succeeded(self) -> list[SourceOutcome]:
        return [o for o in self.outcomes if o.succeeded]

    def stats(self) -> dict[str, int]:
        return {"sources": len(self.outcomes), "sources_ok": len(self.succeeded),
                "sources_failed": len(self.failed), "items_new": len(self.new_item_ids),
                "items_backfill": sum(o.backfill for o in self.outcomes),
                "mentions_new": sum(o.mentions for o in self.outcomes)}


def followed_site_keys(sources: Iterable[Source], generic_sites: Sequence[str]) -> frozenset[str]:
    """Takip edilen kaynakların site anahtarları. Genel siteler (huggingface.co gibi) sayılmaz."""
    generic = set(generic_sites)
    keys = {urls.site_key(s.url) for s in sources if s.kind in SITE_KINDS}
    return frozenset(k for k in keys if k and k not in generic)


def backfill_rule(source: Source, window: Window, max_window_days: int):
    """Bültene girmeyecek "geçmiş" maddeleri belirler (docs/01 Ö1, docs/02 bölüm 7).

    Kaynak ilk kez çekiliyorsa pencereden eski her madde geçmiştir. Sonraki çekimlerde geç fark
    edilen yazı bültene girebilir, ama pencere başlangıcından 7 günden eskiyse girmez.
    """
    first_fetch = source.last_ok_at is None
    cutoff = window.start if first_fetch else window.start - timedelta(days=max_window_days)

    def rule(raw: RawItem) -> bool:
        return raw.backfill or (raw.published_at is not None and raw.published_at < cutoff)
    return rule


def describe_error(exc: BaseException) -> str:
    if isinstance(exc, HttpError):
        return exc.reason
    if isinstance(exc, FetchError):
        return str(exc)
    return f"beklenmeyen hata: {type(exc).__name__}"


def select_sources(conn: sqlite3.Connection, *, schedule: str = "daily", kind: str | None = None,
                   key: str | None = None) -> list[Source]:
    sources = repo_sources.list_sources(conn, schedule=schedule, statuses=repo_sources.FETCHED_STATUSES)
    return [s for s in sources if (kind is None or s.kind == kind) and (key is None or s.key == key)]


async def fetch_sources(conn: sqlite3.Connection, cfg: Config, window: Window, *,
                        sources: Sequence[Source] | None = None, http: HttpClient | None = None,
                        save: bool = True) -> FetchReport:
    """Kaynakları eşzamanlı çeker. Bir kaynağın hatası diğerlerini durdurmaz.

    save=False iken maddeler ve sağlık bilgisi yazılmaz (kaynaklar kontrol).
    Reddit istekleri HTTP istemcisinin tek sırasından geçer; bu işlev sıranın bitmesini bekler.
    """
    if sources is None:
        sources = select_sources(conn)
    all_sources = repo_sources.list_sources(conn, statuses=repo_sources.FETCHED_STATUSES)
    own_http = http is None
    http = http or HttpClient(cfg.settings.fetch)
    ctx = FetchContext(
        http=http, settings=cfg.settings, window_start=window.start, window_end=window.end,
        known_ids=lambda source: repo_items.known_external_ids(conn, source.id),
        followed_sites=followed_site_keys(all_sources, cfg.settings.discovery.generic_sites),
    )
    try:
        outcomes = await asyncio.gather(*(_fetch_one(conn, cfg, window, source, ctx, save) for source in sources))
    finally:
        if own_http:
            await http.aclose()
    report = FetchReport(outcomes=list(outcomes))
    report.notices = collect_notices(conn, cfg, report)
    logger.info("çekim bitti: %s", report.stats())
    return report


async def _fetch_one(conn: sqlite3.Connection, cfg: Config, window: Window, source: Source,
                     ctx: FetchContext, save: bool) -> SourceOutcome:
    fetcher = registry.get_fetcher(source.kind)
    if fetcher is None:
        return SourceOutcome(source, SKIPPED, error=f"'{source.kind}' türünün çekicisi yok")
    started = time.perf_counter()
    try:
        result: FetchResult = await fetcher.fetch(source, ctx)
    except Exception as exc:  # tek kaynağın hatası çalıştırmayı durdurmaz
        error = describe_error(exc)
        if not isinstance(exc, (HttpError, FetchError)):
            logger.exception("kaynak çekilirken beklenmeyen hata: %s", source.key)
        else:
            logger.info("kaynak çekilemedi: %s (%s)", source.key, error)
        if save:
            health.mark_failure(conn, source, error)
        return SourceOutcome(source, FAILED, error=error, duration_s=time.perf_counter() - started)

    outcome = SourceOutcome(source, NOT_MODIFIED if result.not_modified else OK,
                            item_count=len(result.items), duration_s=time.perf_counter() - started)
    dates = [i.published_at for i in result.items if i.published_at]
    outcome.newest = max(dates) if dates else None
    if save:
        with db.transaction(conn):
            if result.items:
                inserted = repo_items.insert_items(
                    conn, source, result.items,
                    partial_chars=cfg.settings.bulletin.partial_content_chars,
                    is_backfill=backfill_rule(source, window, cfg.settings.bulletin.max_window_days))
                outcome.new_ids, outcome.backfill = inserted.new_ids, inserted.backfill
                outcome.updated_ids = inserted.updated_ids
                # Puanı güncellenen hikâyenin anma gücü de artabilir, bu yüzden onlar da geçirilir.
                outcome.mentions = mentions.record_for_items(
                    conn, cfg, ctx.followed_sites, [*inserted.new_ids, *inserted.updated_ids])
            health.mark_success(conn, source, etag=result.etag, last_modified=result.last_modified,
                                last_item_at=timeutil.iso(outcome.newest) if outcome.newest else None,
                                not_modified=result.not_modified)
    return outcome


def collect_notices(conn: sqlite3.Connection, cfg: Config, report: FetchReport) -> list[str]:
    """Bülten başlığına girecek kaynak notları."""
    notices: list[str] = []
    if report.failed:
        notices.append(render.notice_sources_failed_now(len(report.failed)))
    min_days = cfg.settings.health.notice_fail_days
    broken = health.broken_sources(conn, min_days)
    if broken:
        notices.append(render.notice_sources_broken([b.name for b in broken], min_days))
    return notices
