"""Haftalık hattın orkestrasyonu: dönem, aşama makinesi, bölümler (docs/02 bölüm 4 ve 7, docs/05 bölüm 4).

Rapor bölümlerden oluşur; her bölüm kendi modülünde üç isteğe bağlı adım tanımlar: haftalık kaynağını
çekme, zenginleştirme ve mesaj üretme. Bir bölümün hatası diğerlerini durdurmaz.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from haberajansi import config as config_mod
from haberajansi import log, prefs, timeutil
from haberajansi.bot import render
from haberajansi.bot.messenger import Messenger, keyboard_to_json
from haberajansi.config import Config
from haberajansi.db import repo_bulletins
from haberajansi.db.repo_bulletins import Bulletin
from haberajansi.llm import health, registry
from haberajansi.pipeline import fakes
from haberajansi.pipeline import run as pipeline_run
from haberajansi.pipeline.run import PipelineBusy, RunContext
from haberajansi.sources.http import HttpClient

logger = log.get("weekly")

KIND = "weekly"
STAGES = ("created", "fetched", "enriched", "composed", "sending", "sent")
# Mesaj sırası (docs/05 bölüm 4). Kaydı olmayan bölüm atlanır; her bölüm kendi adımında eklenir.
SECTION_ORDER = ("top10", "karne", "learning", "discovery", "models", "trending")

SECTION_MODULES: tuple[str, ...] = ("top10", "karne", "learning_path", "discovery", "models_status", "trending")

Step = Callable[[RunContext], Awaitable[None]]


@dataclass(frozen=True)
class Section:
    name: str
    label: str                                                   # notlarda geçen ad
    fetch: Step | None = None                                    # haftalık kaynağı çeker
    enrich: Step | None = None                                   # hesap ve model işi
    compose: Callable[[RunContext], list[dict[str, Any]]] | None = None


_sections: dict[str, Section] = {}


def register(section: Section) -> Section:
    _sections[section.name] = section
    return section


def _load_sections() -> None:
    # Bölüm modülleri içe aktarılınca kendilerini kaydeder.
    import importlib

    for name in SECTION_MODULES:
        importlib.import_module(f"haberajansi.weekly.{name}")


def sections() -> list[Section]:
    _load_sections()
    return [_sections[name] for name in SECTION_ORDER if name in _sections]


def message(section: str, body: str, keyboard: Any = None, ref_id: int | None = None) -> dict[str, Any]:
    return {"section": section, "ref_id": ref_id, "body": body, "keyboard": keyboard_to_json(keyboard)}


# --- dönem ---

@dataclass(frozen=True)
class Plan:
    period_key: str               # ISO hafta, örnek 2026-W41
    window_start: datetime        # o haftanın pazartesi 00:00'ı
    early: bool                   # vadesi gelmeden istenen rapor; vade gelince yenisi gönderilir
    existing: Bulletin | None


def last_slot(conn: sqlite3.Connection, cfg: Config) -> datetime:
    return timeutil.last_weekly_slot(prefs.weekly_day(conn, cfg), prefs.weekly_time(conn, cfg))


def is_final(bulletin: Bulletin | None) -> bool:
    """Vadesinde (ya da sonrasında) gönderilmiş rapor."""
    return bulletin is not None and bulletin.stage == "sent" and not bulletin.stats.get("early")


def plan(conn: sqlite3.Connection, cfg: Config, *, dry_run: bool = False) -> Plan:
    """Şimdi hazırlanacak raporun dönemi.

    Son vadenin haftası raporlanmadıysa o hafta (kaçan rapor yakalanır). Raporlandıysa ve yeni hafta
    başladıysa içinde bulunulan hafta "erken" rapor olarak hazırlanır.
    """
    slot = last_slot(conn, cfg)
    key = timeutil.week_key(slot)
    current = timeutil.week_key()
    if dry_run:
        # Önizleme her zaman içinde bulunulan haftayı gösterir.
        return Plan(current, timeutil.week_start(), False, repo_bulletins.find(conn, KIND, current, dry_run=True))
    existing = repo_bulletins.find(conn, KIND, key, dry_run=dry_run)
    if not is_final(existing) or current == key:
        return Plan(key, timeutil.week_start(slot), False, existing)
    return Plan(current, timeutil.week_start(), True, repo_bulletins.find(conn, KIND, current, dry_run=dry_run))


def week_bulletins(ctx: RunContext) -> list[Bulletin]:
    """Raporun kapsadığı günlük bültenler."""
    return repo_bulletins.sent_between(ctx.conn, "daily", ctx.bulletin.window_start, ctx.bulletin.window_end)


# --- adımlar ---

async def _each(ctx: RunContext, attr: str) -> None:
    for section in sections():
        step = getattr(section, attr)
        if step is None:
            continue
        try:
            await step(ctx)
        except Exception:
            logger.exception("haftalık rapor: %s bölümü '%s' adımında düştü", section.name, attr)
            ctx.note(render.weekly_section_failed(section.label))


async def _step_fetch(ctx: RunContext) -> None:
    await _each(ctx, "fetch")


async def _step_enrich(ctx: RunContext) -> None:
    await _each(ctx, "enrich")


def header(ctx: RunContext) -> str:
    conn, bulletin = ctx.conn, ctx.bulletin
    start, end = timeutil.parse_iso(bulletin.window_start), timeutil.parse_iso(bulletin.window_end)
    dailies = week_bulletins(ctx)
    days = max(1, (timeutil.local_date(end) - timeutil.local_date(start)).days + 1)
    roles = health.week_summary(conn, ctx.cfg, days)
    line = render.weekly_health_line(sum(r.calls for r in roles), sum(r.fallbacks for r in roles),
                                     len(health.quota_days(conn, days)))
    return render.weekly_header(timeutil.to_local(start), timeutil.to_local(end), bulletins=len(dailies),
                                stories=sum(int(b.stats.get("stories", 0)) for b in dailies), health_line=line,
                                summary=bulletin.stats.get("summary"), notices=bulletin.notices)


async def _step_compose(ctx: RunContext) -> None:
    messages: list[dict[str, Any]] = []
    for section in sections():
        if section.compose is None:
            continue
        try:
            messages += section.compose(ctx)
        except Exception:
            logger.exception("haftalık rapor: %s bölümü yazılamadı", section.name)
            ctx.note(render.weekly_section_failed(section.label))
    messages.insert(0, message("header", header(ctx)))
    repo_bulletins.replace_messages(ctx.conn, ctx.bulletin.id, messages)
    ctx.stat(messages=len(messages))


async def _step_send(ctx: RunContext) -> None:
    from haberajansi.bot.outbox import deliver

    await deliver(ctx.conn, ctx.cfg, ctx.bulletin, ctx.messenger)


async def _noop(ctx: RunContext) -> None:
    return None


STEPS: list[tuple[str, Step]] = [("fetched", _step_fetch), ("enriched", _step_enrich), ("composed", _step_compose)]
SEND_STEPS: list[tuple[str, Step]] = [("sending", _noop), ("sent", _step_send)]


def _open(conn: sqlite3.Connection, cfg: Config, dry_run: bool) -> Bulletin:
    target = plan(conn, cfg, dry_run=dry_run)
    existing = target.existing
    if existing is not None and (dry_run or (existing.stage == "sent" and existing.stats.get("early")
                                             and not target.early)):
        # Kuru kayıt her seferinde yenilenir; erken gönderilmiş raporun yerine vadesinde yenisi hazırlanır.
        repo_bulletins.delete(conn, existing.id)
        existing = None
    if existing is not None:
        return existing
    bulletin = repo_bulletins.create(conn, kind=KIND, period_key=target.period_key, dry_run=dry_run,
                                     window_start=timeutil.iso(target.window_start), window_end=timeutil.iso())
    repo_bulletins.update_stats(conn, bulletin, early=target.early, failures=0)
    return bulletin


async def run_weekly(conn: sqlite3.Connection, cfg: Config | None = None, *, dry_run: bool = False,
                     messenger: Messenger | None = None, http: HttpClient | None = None,
                     retry_failed: bool = False) -> Bulletin:
    """Haftalık raporu hazırlar; yarıda kaldıysa kaldığı aşamadan sürdürür.

    Dönemin raporu gönderildiyse hiçbir şey yapmadan onu döndürür. Günlük hatla aynı kilidi kullanır.
    """
    if not pipeline_run.try_lock():
        raise PipelineBusy("Başka bir hat çalışıyor.")
    cfg = cfg or config_mod.get()
    own_http = http is None
    http = http or HttpClient(cfg.settings.fetch)
    try:
        if not registry.fake_mode():
            fakes.purge_fake(conn)
        bulletin = _open(conn, cfg, dry_run)
        if bulletin.stage == "sent":
            return bulletin
        if bulletin.stage == repo_bulletins.FAILED:
            if not retry_failed:
                return bulletin
            failed_at = (bulletin.error or "").split(":")[0]
            previous = STAGES[max(0, STAGES.index(failed_at) - 1)] if failed_at in STAGES else "created"
            repo_bulletins.set_stage(conn, bulletin, previous)
            repo_bulletins.update_stats(conn, bulletin, failures=0)
        if bulletin.stage == "created":
            # Rapor anına kadar olan her şey kapsanır; yarıda kalan rapor aynı pencereyle sürer.
            repo_bulletins.set_window_end(conn, bulletin, timeutil.iso())
        ctx = RunContext(conn=conn, cfg=cfg, bulletin=bulletin, dry_run=dry_run, messenger=messenger, http=http)
        if await pipeline_run._advance(ctx, STEPS, STAGES):
            if dry_run:
                await pipeline_run.PREVIEW_STEP(ctx)
                repo_bulletins.set_finished(conn, bulletin)
            elif await pipeline_run._advance(ctx, SEND_STEPS, STAGES) and bulletin.stage == "sent":
                repo_bulletins.set_finished(conn, bulletin)
        await pipeline_run._send_alerts(ctx)
        return bulletin
    finally:
        pipeline_run.unlock()
        if own_http:
            await http.aclose()


def due(conn: sqlite3.Connection, cfg: Config, *, dry_run: bool = False) -> bool:
    """Haftalık raporun vadesi geldi mi (docs/02 bölüm 7).

    Son vadenin (varsayılan pazar 10:00) haftası için gönderilmiş rapor yoksa vadesi gelmiştir; süreç o gün
    kapalıysa açıldığı ilk gün yakalanır. Vadeden önce hiç günlük bülten gönderilmediyse (uygulama yeni
    kurulmuş) rapor kendiliğinden çıkmaz.
    """
    if prefs.is_paused(conn):
        return False
    from haberajansi.bot import guard

    slot = last_slot(conn, cfg)
    existing = repo_bulletins.find(conn, KIND, timeutil.week_key(slot), dry_run=dry_run)
    if dry_run:
        # Sahte Telegram kipi: bu haftanın vadesi geldiyse önizleme bir kez yazılır.
        return timeutil.week_key(slot) == timeutil.week_key() and (existing is None or existing.finished_at is None)
    if guard.owner_chat_id(conn) is None:
        return False
    if existing is None:
        return bool(repo_bulletins.sent_between(conn, "daily", timeutil.iso(slot - timedelta(days=3650)),
                                                timeutil.iso(slot)))
    if existing.stage == repo_bulletins.FAILED:
        return False
    return existing.stage != "sent" or bool(existing.stats.get("early"))
