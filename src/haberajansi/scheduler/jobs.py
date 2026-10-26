"""Zamanlanmış işlerin vade koşulları (docs/01 D1, docs/02 bölüm 7)."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from haberajansi import log, prefs, timeutil
from haberajansi.bot import guard, render
from haberajansi.bot.messenger import Messenger
from haberajansi.config import Config
from haberajansi.db import repo_bulletins, repo_misc, repo_state
from haberajansi.db.repo_sources import Source
from haberajansi.personalization import feedback

logger = log.get("scheduler")

REMINDER_DATE_KEY = "last_reminder_date"


def time_passed(hhmm: str, now: datetime | None = None) -> bool:
    """Yerel saat verilen saati geçti mi. Bozuk değer hiçbir zaman geçmiş sayılmaz."""
    parsed = timeutil.parse_hhmm(hhmm)
    if parsed is None:
        return False
    local = timeutil.to_local(now or timeutil.now())
    return (local.hour, local.minute) >= parsed


def daily_due(conn: sqlite3.Connection, cfg: Config, *, dry_run: bool = False) -> bool:
    """Günlük bültenin vadesi geldi mi.

    Koşul: sahip eşleştirilmiş, duraklatılmamış, yerel saat bülten saatini geçmiş ve bugün için
    gönderilmiş kayıt yok. Yarıda kalmış bülten vadesi gelmiş sayılır (kaldığı aşamadan sürer);
    üç kez düşüp 'failed' olan bülten kendiliğinden yeniden denenmez, /bulten ile denenir.
    Mac günlerce kapalı kaldıysa kaçan günler için ayrı bülten çıkmaz: tek bülten, geniş pencere.
    """
    if prefs.is_paused(conn) or not time_passed(prefs.bulletin_time(conn, cfg)):
        return False
    today = repo_bulletins.find(conn, "daily", timeutil.local_date().isoformat(), dry_run=dry_run)
    if dry_run:
        # Sahte Telegram kipi: sahip gerekmez, bülten yalnızca önizleme dosyasına yazılır, günde bir kez.
        return today is None or today.finished_at is None
    if guard.owner_chat_id(conn) is None:
        return False
    return today is None or today.stage not in ("sent", repo_bulletins.FAILED)


def weekly_due(conn: sqlite3.Connection, cfg: Config, *, dry_run: bool = False) -> bool:
    """Haftalık raporun vadesi geldi mi; kural weekly/run.py içindedir."""
    from haberajansi.weekly import run as weekly_run

    return weekly_run.due(conn, cfg, dry_run=dry_run)


def poll_due(conn: sqlite3.Connection, now: datetime | None = None) -> list[Source]:
    """Bültenler arasında ayrıca çekilecek kaynaklar (sources.yaml, options.poll_hours).

    Bu akışlar yalnızca son birkaç saati tutar; günde bir çekim haberlerin çoğunu kaçırır. Çekilen
    maddeler bir sonraki bültenin penceresine girer. Bülten duraklatıldıysa çekim de yapılmaz.
    """
    from haberajansi.sources import orchestrate

    if prefs.is_paused(conn):
        return []
    now = now or timeutil.now()
    due = []
    for source in orchestrate.select_sources(conn):
        hours = source.options.get("poll_hours")
        if not hours:
            continue
        last = timeutil.parse_iso(source.last_fetch_at)
        if last is None or (now - last).total_seconds() >= float(hours) * 3600:
            due.append(source)
    return due


def run_maintenance(conn: sqlite3.Connection, cfg: Config) -> list[str]:
    """Kısa süren bakım işleri; her turda çağrılır, vadesi gelen çalışır. Çalışan işlerin adlarını döndürür."""
    from haberajansi.tools import backup

    done = []
    if feedback.decay_if_due(conn, cfg):
        done.append("decay")
    if backup.run_if_due(conn, cfg) is not None:
        done.append("backup")
    return done


def reminder_due(conn: sqlite3.Connection, cfg: Config) -> tuple[int, int] | None:
    """Akşam hatırlatmasının vadesi geldiyse (okunmamış, toplam) "mutlaka oku" sayısı (docs/01 D5).

    Koşul: hatırlatma açık, saati geçmiş, bugün gönderilmemiş, sahip eşleşmiş, bugünün bülteni
    gönderilmiş ve en az bir "mutlaka oku" haberi okunmamış.
    """
    when = prefs.reminder_time(conn, cfg)
    today = timeutil.local_date().isoformat()
    if not when or not time_passed(when) or repo_misc.get_setting(conn, REMINDER_DATE_KEY) == today:
        return None
    if guard.owner_chat_id(conn) is None:
        return None
    bulletin = repo_bulletins.find(conn, "daily", today, dry_run=False)
    if bulletin is None or bulletin.stage != "sent":
        return None
    read, total = repo_state.section_progress(conn, bulletin.id, "must")
    return (total - read, total) if total > read else None


async def send_reminder_if_due(conn: sqlite3.Connection, cfg: Config, messenger: Messenger | None) -> bool:
    """Vadesi geldiyse hatırlatmayı gönderir; günde en çok bir kez. Gönderilemezse sonraki turda yeniden denenir."""
    due = reminder_due(conn, cfg)
    if due is None or messenger is None:
        return False
    try:
        await messenger.send(render.reminder(*due))
    except Exception as exc:
        logger.warning("hatırlatma gönderilemedi: %s", type(exc).__name__)
        return False
    repo_misc.set_setting(conn, REMINDER_DATE_KEY, timeutil.local_date().isoformat())
    repo_misc.add_event(conn, "reminder_sent", data={"unread": due[0], "total": due[1]})
    return True
