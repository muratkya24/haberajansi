"""Gönderim kuyruğu: bülten mesajları sırayla gönderilir, gönderilen her mesajın kimliği hemen yazılır."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable

from haberajansi import db, log, timeutil
from haberajansi.bot.messenger import Keyboard, Messenger, keyboard_from_json
from haberajansi.config import Config
from haberajansi.db import repo_bulletins, repo_misc, repo_stories
from haberajansi.db.repo_bulletins import Bulletin

logger = log.get("bot")


async def send_pending(conn: sqlite3.Connection, cfg: Config, bulletin: Bulletin, messenger: Messenger) -> int:
    """Bekleyen mesajları en az send_interval_s arayla gönderir. Gönderilen sayıyı döndürür.

    Bir gönderim hata verirse o ana kadar gidenler kayıtlıdır; yeniden çalıştırma yalnızca kalanları gönderir.
    """
    interval = cfg.settings.telegram.send_interval_s
    rows = repo_bulletins.pending_messages(conn, bulletin.id)
    for index, row in enumerate(rows):
        if index:
            await timeutil.sleep(interval)
        message_id = await messenger.send(row["body"], keyboard_from_json(row["keyboard"]),
                                          preview_url=row["preview_url"])
        repo_bulletins.mark_message_sent(conn, row["id"], message_id)
    return len(rows)


def finish(conn: sqlite3.Connection, bulletin: Bulletin) -> None:
    """Bütün mesajlar gitti: teslim bilgisi haberlere işlenir, olay kaydı yazılır."""
    with db.transaction(conn):
        # Haftalık rapor haber teslim etmez; haberler günlük bültenlerde teslim edilmiştir.
        delivered = repo_stories.mark_delivered(conn, bulletin.id) if bulletin.kind == "daily" else 0
        if bulletin.kind == "daily":
            from haberajansi.qa import index

            index.update_bulletin(conn, bulletin.id)      # gönderilen haberler arşiv aramasına girer
        repo_bulletins.set_sent(conn, bulletin)
        repo_misc.add_event(conn, "bulletin_sent", ref_type="bulletin", ref_id=bulletin.id,
                            data={"kind": bulletin.kind, "period_key": bulletin.period_key, "stories": delivered})
    logger.info("bülten %s gönderildi (%s haber)", bulletin.id, delivered)


async def deliver(conn: sqlite3.Connection, cfg: Config, bulletin: Bulletin, messenger: Messenger | None) -> None:
    """Hattın gönderim adımı. Kuru çalıştırmada çağrılmaz."""
    if bulletin.dry_run:
        raise RuntimeError("kuru çalıştırma bülteni gönderilmez")
    if messenger is None:
        raise RuntimeError("Telegram bağlantısı yok, bülten gönderilemedi")
    sent = await send_pending(conn, cfg, bulletin, messenger)
    finish(conn, bulletin)
    repo_bulletins.update_stats(conn, bulletin, messages_sent=int(bulletin.stats.get("messages_sent", 0)) + sent)


async def resend(conn: sqlite3.Connection, cfg: Config, bulletin: Bulletin, messenger: Messenger, *,
                 restate: Callable[[Keyboard | None], Keyboard | None] | None = None) -> int:
    """Gönderilmiş bültenin mesajlarını yeniden gönderir; düğmeler güncel durumu gösterir.

    Mesaj kimlikleri yeni mesajlarınkiyle değişir. Teslim bilgisi ve olay kaydı yinelenmez.
    """
    interval = cfg.settings.telegram.send_interval_s
    rows = repo_bulletins.messages(conn, bulletin.id)
    for index, row in enumerate(rows):
        if index:
            await timeutil.sleep(interval)
        keyboard = keyboard_from_json(row["keyboard"])
        message_id = await messenger.send(row["body"], restate(keyboard) if restate else keyboard,
                                          preview_url=row["preview_url"])
        repo_bulletins.mark_message_sent(conn, row["id"], message_id)
    repo_misc.add_event(conn, "bulletin_resent", ref_type="bulletin", ref_id=bulletin.id)
    return len(rows)
