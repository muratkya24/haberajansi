"""Zamanlayıcı: her dakika vadesi gelen işlere bakar, hattı ayrı bir görev olarak başlatır.

Mac uykudayken döngü de durur; uyanınca ilk denetim kaçan işi yakalar (docs/01 D1).
"""
from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Callable

from haberajansi import log
from haberajansi.bot.messenger import Messenger
from haberajansi.config import Config
from haberajansi.pipeline import run as pipeline_run
from haberajansi.scheduler import jobs

logger = log.get("scheduler")


class Scheduler:
    def __init__(self, conn: sqlite3.Connection, cfg: Config,
                 messenger_provider: Callable[[], Messenger | None]) -> None:
        self.conn = conn
        self.cfg = cfg
        # Sahip sonradan eşleşebilir; Messenger her işte yeniden istenir.
        self.messenger_provider = messenger_provider
        self._task: asyncio.Task[None] | None = None
        self.ticks = 0

    # --- durum ---

    def busy(self) -> bool:
        return (self._task is not None and not self._task.done()) or pipeline_run.is_running()

    # --- işler ---

    async def _run_bulletin(self, retry_failed: bool) -> None:
        try:
            bulletin = await pipeline_run.run_daily(self.conn, self.cfg, messenger=self.messenger_provider(),
                                                    retry_failed=retry_failed)
            logger.info("günlük hat bitti: bülten %s, aşama %s", bulletin.id, bulletin.stage)
        except pipeline_run.PipelineBusy:
            logger.info("hat zaten çalışıyor, yeni çalıştırma atlandı")
        except asyncio.CancelledError:
            logger.info("günlük hat kapanış nedeniyle durduruldu; aşama bilgisi korunuyor")
            raise
        except Exception:
            logger.exception("günlük hat beklenmeyen hatayla durdu")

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
        if jobs.daily_due(self.conn, self.cfg):
            return self.start_bulletin(retry_failed=False)
        return False

    async def wait_idle(self) -> None:
        """Çalışan iş bitene kadar bekler (testler ve tek seferlik kullanım için)."""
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
        if self._task is not None and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        self._task = None
