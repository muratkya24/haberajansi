"""Uzun ömürlü süreç: Telegram botu ve zamanlayıcı aynı asyncio döngüsünde (docs/02 bölüm 2)."""
from __future__ import annotations

import asyncio
import sqlite3
from typing import Any

from haberajansi import log
from haberajansi.bot import guard
from haberajansi.bot.app import BotOffline, TelegramBot, require_token
from haberajansi.bot.messenger import Messenger
from haberajansi.config import Config
from haberajansi.scheduler.loop import Scheduler, install_signal_handlers

logger = log.get("service")


async def _wait(stop: asyncio.Event, seconds: float) -> None:
    try:
        await asyncio.wait_for(stop.wait(), timeout=seconds)
    except TimeoutError:
        pass


async def serve(conn: sqlite3.Connection, cfg: Config, *, fake_telegram: bool = False,
                stop: asyncio.Event | None = None, base_url: str | None = None,
                scheduler_options: dict[str, Any] | None = None) -> int:
    """Botu ve zamanlayıcıyı başlatır, kapanış sinyaline kadar çalışır.

    fake_telegram: Telegram'a bağlanılmaz; bülten kuru çalışır ve out/ altına önizleme olarak yazılır.
    Belirteç yoksa ya da geçersizse BotSetupError fırlatır.
    """
    remove_handlers = None
    if stop is None:
        stop = asyncio.Event()
        remove_handlers = install_signal_handlers(stop)
    bot: TelegramBot | None = None

    def messenger() -> Messenger | None:
        if bot is None or guard.owner_chat_id(conn) is None:
            return None
        return bot.messenger()

    scheduler = Scheduler(conn, cfg, messenger, dry_run=fake_telegram, **(scheduler_options or {}))
    try:
        if not fake_telegram:
            token = require_token()
            while not stop.is_set():
                bot = TelegramBot(conn, cfg, token, base_url=base_url, start_bulletin=scheduler.start_bulletin,
                                  start_weekly=scheduler.start_weekly)
                try:
                    await bot.start()
                    break
                except BotOffline as exc:
                    # Mac internetsiz açılmış olabilir: süreç kapanmaz, bağlantıyı bekler.
                    wait = cfg.settings.scheduler.startup_retry_s
                    logger.warning("Telegram'a ulaşılamadı (%s), %.0f saniye sonra yeniden denenecek", exc, wait)
                    await bot.stop()
                    bot = None
                    await _wait(stop, wait)
        logger.info("süreç başladı (%s)", "sahte Telegram" if fake_telegram else "Telegram")
        await scheduler.run(stop)
        return 0
    finally:
        await scheduler.shutdown()
        if bot is not None:
            await bot.stop()
        if remove_handlers is not None:
            remove_handlers()
        logger.info("süreç kapandı (%s zamanlayıcı turu)", scheduler.ticks)
