"""Günlük hattın orkestrasyonu: aşama makinesi, devam ettirme, tek hat kilidi (docs/02 bölüm 4)."""
from __future__ import annotations

import sqlite3
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from haberajansi import config as config_mod
from haberajansi import log, timeutil
from haberajansi.bot import render
from haberajansi.bot.messenger import Messenger
from haberajansi.config import Config
from haberajansi.db import repo_bulletins
from haberajansi.db.repo_bulletins import Bulletin
from haberajansi.llm import registry
from haberajansi.pipeline import fakes
from haberajansi.pipeline.window import Window, compute_window
from haberajansi.sources.http import HttpClient

logger = log.get("pipeline")

STAGES = ("created", "fetched", "digested", "clustered", "triaged", "ranked", "enriched", "composed",
          "sending", "sent")

_running = False


class PipelineBusy(Exception):
    """Başka bir hat çalışıyor."""


@dataclass
class RunContext:
    conn: sqlite3.Connection
    cfg: Config
    bulletin: Bulletin
    dry_run: bool
    messenger: Messenger | None
    http: HttpClient
    extras: dict[str, object] = field(default_factory=dict)

    @property
    def window(self) -> Window:
        start = timeutil.parse_iso(self.bulletin.window_start)
        end = timeutil.parse_iso(self.bulletin.window_end)
        return Window(start=start, end=end, first_run=bool(self.bulletin.stats.get("first_run")))

    def stat(self, **values: object) -> None:
        repo_bulletins.update_stats(self.conn, self.bulletin, **values)

    def note(self, text: str) -> None:
        repo_bulletins.add_notice(self.conn, self.bulletin, text)


Step = Callable[[RunContext], Awaitable[None]]


async def _noop(ctx: RunContext) -> None:
    return None


async def _step_fetch(ctx: RunContext) -> None:
    from haberajansi.sources.orchestrate import fetch_sources

    report = await fetch_sources(ctx.conn, ctx.cfg, ctx.window, http=ctx.http)
    ctx.stat(**report.stats())
    for notice in report.notices:
        ctx.note(notice)


async def _step_digest(ctx: RunContext) -> None:
    from haberajansi.pipeline.digest import step_digest

    await step_digest(ctx)


async def _step_cluster(ctx: RunContext) -> None:
    from haberajansi.pipeline.cluster import step_cluster

    await step_cluster(ctx)


async def _step_triage(ctx: RunContext) -> None:
    from haberajansi.pipeline.triage import step_triage

    await step_triage(ctx)


async def _step_rank(ctx: RunContext) -> None:
    from haberajansi.pipeline.tiers import step_rank

    await step_rank(ctx)


async def _step_enrich(ctx: RunContext) -> None:
    from haberajansi.pipeline.brief import step_enrich

    await step_enrich(ctx)


async def _step_compose(ctx: RunContext) -> None:
    from haberajansi.pipeline.compose import step_compose

    await step_compose(ctx)


async def _step_preview(ctx: RunContext) -> None:
    from haberajansi.tools.preview import write_preview

    ctx.stat(preview=str(write_preview(ctx.conn, ctx.bulletin)))


async def _step_send(ctx: RunContext) -> None:
    from haberajansi.bot.outbox import deliver

    await deliver(ctx.conn, ctx.cfg, ctx.bulletin, ctx.messenger)


# Her adım, bülteni adını taşıdığı aşamaya getirir. Gövdeler kendi modüllerinde.
STEPS: list[tuple[str, Step]] = [
    ("fetched", _step_fetch),
    ("digested", _step_digest),
    ("clustered", _step_cluster),
    ("triaged", _step_triage),
    ("ranked", _step_rank),
    ("enriched", _step_enrich),
    ("composed", _step_compose),
]
# Bülten "composed" olduktan sonra: kuru çalıştırmada önizleme, gerçekte gönderim.
PREVIEW_STEP: Step = _step_preview
SEND_STEPS: list[tuple[str, Step]] = [("sending", _noop), ("sent", _step_send)]


def is_running() -> bool:
    return _running


def try_lock() -> bool:
    """Tek hat kilidini alır; başka hat çalışıyorsa False. Haftalık hat da aynı kilidi kullanır."""
    global _running
    if _running:
        return False
    _running = True
    return True


def unlock() -> None:
    global _running
    _running = False


def _open(conn: sqlite3.Connection, cfg: Config, dry_run: bool) -> Bulletin:
    """Bugünün bülten kaydını bulur ya da açar. Kuru çalıştırma kaydı her seferinde yenilenir."""
    period_key = timeutil.local_date().isoformat()
    existing = repo_bulletins.find(conn, "daily", period_key, dry_run=dry_run)
    if existing and dry_run:
        repo_bulletins.delete(conn, existing.id)
        existing = None
    if existing:
        return existing
    window = compute_window(conn, cfg.settings)
    bulletin = repo_bulletins.create(conn, kind="daily", period_key=period_key, dry_run=dry_run,
                                     window_start=timeutil.iso(window.start), window_end=timeutil.iso(window.end))
    repo_bulletins.update_stats(conn, bulletin, first_run=window.first_run, failures=0)
    return bulletin


async def _advance(ctx: RunContext, steps: list[tuple[str, Step]], stages: Sequence[str] = STAGES) -> bool:
    """Bültenin henüz ulaşmadığı aşamaların adımlarını sırayla çalıştırır. Hata olursa False."""
    bulletin = ctx.bulletin
    for stage, step in steps:
        if stages.index(stage) <= stages.index(bulletin.stage):
            continue
        try:
            await step(ctx)
        except Exception as exc:  # hiçbir hata süreci düşürmez; aşama olduğu yerde kalır
            logger.exception("bülten %s '%s' aşamasında düştü", bulletin.id, stage)
            failures = int(bulletin.stats.get("failures", 0)) + 1
            reason = f"{stage}: {type(exc).__name__}: {exc}"
            ctx.stat(failures=failures)
            repo_bulletins.set_error(ctx.conn, bulletin, reason)
            if failures >= ctx.cfg.settings.bulletin.max_failures:
                repo_bulletins.set_stage(ctx.conn, bulletin, repo_bulletins.FAILED)
                repo_bulletins.set_error(ctx.conn, bulletin, reason)
                if ctx.messenger is not None and not ctx.dry_run:
                    try:
                        failed = render.weekly_failed if bulletin.kind == "weekly" else render.bulletin_failed
                        await ctx.messenger.send(failed(reason))
                    except Exception:
                        logger.exception("hata mesajı gönderilemedi")
            return False
        repo_bulletins.set_stage(ctx.conn, bulletin, stage)
        logger.info("bülten %s aşama: %s", bulletin.id, stage)
    return True


async def _send_alerts(ctx: RunContext) -> None:
    """Hat bittikten sonra model uyarıları. Ham bülten uyarısı yalnızca bülten gittiyse gönderilir."""
    from haberajansi.bot import alerts

    if ctx.dry_run or ctx.messenger is None:
        return
    try:
        bulletin = ctx.bulletin if ctx.bulletin.stage == "sent" else None
        await alerts.send_due(ctx.conn, ctx.cfg, ctx.messenger, bulletin)
    except Exception:
        logger.exception("model uyarıları gönderilemedi")


async def run_daily(conn: sqlite3.Connection, cfg: Config | None = None, *, dry_run: bool = False,
                    messenger: Messenger | None = None, http: HttpClient | None = None,
                    retry_failed: bool = False) -> Bulletin:
    """Günlük bülteni hazırlar; yarıda kaldıysa kaldığı aşamadan sürdürür.

    Aynı gün için gönderilmiş gerçek bülten varsa hiçbir şey yapmadan onu döndürür.
    Üç kez düşen bülten 'failed' olur; retry_failed sayacı sıfırlayıp yeniden dener.
    """
    global _running
    if _running:
        raise PipelineBusy("Bülten zaten hazırlanıyor.")
    cfg = cfg or config_mod.get()
    _running = True
    own_http = http is None
    http = http or HttpClient(cfg.settings.fetch)
    try:
        if not registry.fake_mode():
            purged = fakes.purge_fake(conn)
            if any(purged.values()):
                logger.info("sahte model kalıntıları temizlendi: %s", purged)
        bulletin = _open(conn, cfg, dry_run)
        if bulletin.stage == "sent":
            return bulletin
        if bulletin.stage == repo_bulletins.FAILED:
            if not retry_failed:
                return bulletin
            # Düştüğü aşama error alanının başında yazılıdır; önceki aşamalar tamamlanmıştı.
            failed_at = (bulletin.error or "").split(":")[0]
            previous = STAGES[max(0, STAGES.index(failed_at) - 1)] if failed_at in STAGES else "created"
            repo_bulletins.set_stage(conn, bulletin, previous)
            repo_bulletins.update_stats(conn, bulletin, failures=0)
        ctx = RunContext(conn=conn, cfg=cfg, bulletin=bulletin, dry_run=dry_run, messenger=messenger, http=http)
        if await _advance(ctx, STEPS):
            if dry_run:
                await PREVIEW_STEP(ctx)
                repo_bulletins.set_finished(conn, bulletin)
            elif await _advance(ctx, SEND_STEPS) and bulletin.stage == "sent":
                repo_bulletins.set_finished(conn, bulletin)
        # Hat iptal edilirse (kapanış) buraya gelinmez; uyarılar yalnızca hat kendi bitince gider.
        await _send_alerts(ctx)
        return bulletin
    finally:
        _running = False
        if own_http:
            await http.aclose()
