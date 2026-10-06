"""Zamanlanmış işlerin vade koşulları (docs/01 D1, docs/02 bölüm 7)."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from haberajansi import prefs, timeutil
from haberajansi.bot import guard
from haberajansi.config import Config
from haberajansi.db import repo_bulletins
from haberajansi.personalization import feedback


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


def run_maintenance(conn: sqlite3.Connection, cfg: Config) -> list[str]:
    """Kısa süren bakım işleri; her turda çağrılır, vadesi gelen çalışır. Çalışan işlerin adlarını döndürür."""
    done = []
    if feedback.decay_if_due(conn, cfg):
        done.append("decay")
    return done
