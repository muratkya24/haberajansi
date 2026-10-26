"""Zamanlayıcı: her dakika vadesi gelen işlere bakar, hattı ayrı bir görev olarak başlatır.

Mac uykudayken döngü de durur; uyanınca ilk denetim kaçan işi yakalar (docs/01 D1).
"""
from __future__ import annotations

import asyncio
import signal
import sqlite3
from collections.abc import Awaitable, Callable
from contextlib import AbstractContextManager
from datetime import datetime, timedelta
from typing import Any

from haberajansi import log, timeutil
from haberajansi.bot.messenger import Messenger
from haberajansi.config import Config
from haberajansi.pipeline import run as pipeline_run
from haberajansi.scheduler import caffeinate, jobs, net

logger = log.get("scheduler")


class Scheduler:
    def __init__(self, conn: sqlite3.Connection, cfg: Config,
                 messenger_provider: Callable[[], Messenger | None], *,
                 net_check: Callable[[], Awaitable[bool]] | None = None,
                 keep_awake: Callable[[], AbstractContextManager[Any]] = caffeinate.keep_awake,
                 dry_run: bool = False) -> None:
        self.conn = conn
        self.cfg = cfg
        # Sahip sonradan eşleşebilir; Messenger her işte yeniden istenir.
        self.messenger_provider = messenger_provider
        self.net_check = net_check or self._default_net_check
        self.keep_awake = keep_awake
        # Sahte Telegram kipi: hat kuru çalışır, hiçbir haber "gönderildi" diye işaretlenmez.
        self.dry_run = dry_run
        self._task: asyncio.Task[None] | None = None
        # Bültenler arası kısa çekim (poll_hours). Hat sayılmaz: hatırlatma ve bakım onu beklemez.
        self._poll: asyncio.Task[None] | None = None
        self._offline_until: datetime | None = None
        self.ticks = 0

    async def _default_net_check(self) -> bool:
        settings = self.cfg.settings.scheduler
        return await net.online(settings.net_check_hosts, settings.net_timeout_s)

    # --- durum ---

    def busy(self) -> bool:
        return (self._task is not None and not self._task.done()) or pipeline_run.is_running()

    def polling(self) -> bool:
        return self._poll is not None and not self._poll.done()

    async def _wait_poll(self) -> None:
        """Hat aynı veritabanına yazan ara çekimin bitmesini bekler (birkaç saniye)."""
        if self.polling():
            await asyncio.gather(self._poll, return_exceptions=True)

    # --- işler ---

    async def _run_bulletin(self, retry_failed: bool) -> None:
        await self._wait_poll()
        try:
            # Hat süresince boşta uyku engellenir; hata ya da iptal durumunda da bırakılır.
            with self.keep_awake():
                bulletin = await pipeline_run.run_daily(self.conn, self.cfg, messenger=self.messenger_provider(),
                                                        retry_failed=retry_failed, dry_run=self.dry_run)
            logger.info("günlük hat bitti: bülten %s, aşama %s", bulletin.id, bulletin.stage)
        except pipeline_run.PipelineBusy:
            logger.info("hat zaten çalışıyor, yeni çalıştırma atlandı")
        except asyncio.CancelledError:
            logger.info("günlük hat kapanış nedeniyle durduruldu; aşama bilgisi korunuyor")
            raise
        except Exception:
            logger.exception("günlük hat beklenmeyen hatayla durdu")

    async def _run_weekly(self, retry_failed: bool) -> None:
        from haberajansi.weekly import run as weekly_run

        await self._wait_poll()
        try:
            with self.keep_awake():
                bulletin = await weekly_run.run_weekly(self.conn, self.cfg, messenger=self.messenger_provider(),
                                                       retry_failed=retry_failed, dry_run=self.dry_run)
            logger.info("haftalık hat bitti: rapor %s, aşama %s", bulletin.id, bulletin.stage)
        except pipeline_run.PipelineBusy:
            logger.info("hat zaten çalışıyor, haftalık rapor atlandı")
        except asyncio.CancelledError:
            logger.info("haftalık hat kapanış nedeniyle durduruldu; aşama bilgisi korunuyor")
            raise
        except Exception:
            logger.exception("haftalık hat beklenmeyen hatayla durdu")

    async def _run_poll(self, sources: list[Any]) -> None:
        from haberajansi.pipeline import window
        from haberajansi.sources import orchestrate

        try:
            span = window.compute_window(self.conn, self.cfg.settings)
            await orchestrate.fetch_sources(self.conn, self.cfg, span, sources=sources)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("ara çekim beklenmeyen hatayla durdu")

    def start_weekly(self, *, retry_failed: bool = True) -> bool:
        """Haftalık hattı arka planda başlatır. Başka hat çalışıyorsa False. /hafta bunu çağırır."""
        if self.busy():
            return False
        self._task = asyncio.create_task(self._run_weekly(retry_failed), name="haftalik-hat")
        return True

    def start_bulletin(self, *, retry_failed: bool = True) -> bool:
        """Günlük hattı arka planda başlatır. Başka hat çalışıyorsa False. /bulten bunu çağırır."""
        if self.busy():
            return False
        self._task = asyncio.create_task(self._run_bulletin(retry_failed), name="gunluk-hat")
        return True

    async def tick(self) -> bool:
        """Tek denetim turu. Bir iş başlattıysa True."""
        self.ticks += 1
        if self.busy():
            return False
        jobs.run_maintenance(self.conn, self.cfg)
        if not self.dry_run:
            await jobs.send_reminder_if_due(self.conn, self.cfg, self.messenger_provider())
        if self._offline_until is not None and timeutil.now() < self._offline_until:
            return False
        # Günlük bülten önce gelir; haftalık rapor bir sonraki turda başlar. Ara çekim en sonda.
        daily = jobs.daily_due(self.conn, self.cfg, dry_run=self.dry_run)
        weekly = not daily and jobs.weekly_due(self.conn, self.cfg, dry_run=self.dry_run)
        polled = [] if daily or weekly or self.polling() else jobs.poll_due(self.conn)
        if not (daily or weekly or polled):
            return False
        if not await self.net_check():
            # İnternet yok: iş başlatılmaz, net_retry_s sonra yeniden bakılır.
            wait = self.cfg.settings.scheduler.net_retry_s
            self._offline_until = timeutil.now() + timedelta(seconds=wait)
            logger.info("internet yok, hat %.0f saniye sonra yeniden denenecek", wait)
            return False
        self._offline_until = None
        if daily:
            return self.start_bulletin(retry_failed=False)
        if weekly:
            return self.start_weekly(retry_failed=False)
        self._poll = asyncio.create_task(self._run_poll(polled), name="ara-cekim")
        return True

    async def wait_idle(self) -> None:
        """Çalışan iş bitene kadar bekler (testler ve tek seferlik kullanım için)."""
        await self._wait_poll()
        if self._task is not None:
            await asyncio.gather(self._task, return_exceptions=True)

    async def run(self, stop: asyncio.Event) -> None:
        """stop işaretlenene kadar tick_s aralıkla denetler."""
        interval = self.cfg.settings.scheduler.tick_s
        while not stop.is_set():
            try:
                await self.tick()
            except Exception:
                logger.exception("zamanlayıcı turu hata verdi")
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
            except TimeoutError:
                pass

    async def shutdown(self) -> None:
        """Çalışan hattı iptal eder. Bültenin aşaması olduğu yerde kalır, sonraki açılışta sürer."""
        for task in (self._task, self._poll):
            if task is not None and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self._task = self._poll = None


def install_signal_handlers(stop: asyncio.Event) -> Callable[[], None]:
    """SIGTERM ve SIGINT gelince stop işaretlenir; süreç yoklamayı durdurup düzgün kapanır.

    Kaldırma işlevini döndürür.
    """
    loop = asyncio.get_running_loop()
    signals = (signal.SIGTERM, signal.SIGINT)

    def request_stop(name: str) -> None:
        logger.info("%s alındı, kapanıyor", name)
        stop.set()

    for sig in signals:
        loop.add_signal_handler(sig, request_stop, sig.name)

    def remove() -> None:
        for sig in signals:
            loop.remove_signal_handler(sig)

    return remove
