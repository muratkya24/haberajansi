"""Veritabanı yedeği (docs/01 D4): günde bir kez data/backups/ altına, son kopyalar tutulur."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from haberajansi import log, paths, timeutil
from haberajansi.config import Config
from haberajansi.db import repo_misc

logger = log.get("backup")

PREFIX = "haberajansi-"
LAST_DATE_KEY = "last_backup_date"


def backups_dir() -> Path:
    path = paths.data_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def list_backups() -> list[Path]:
    """Yedek dosyaları, en eskisi başta (ad zaman damgası taşıdığı için ada göre sıralıdır)."""
    return sorted(backups_dir().glob(f"{PREFIX}*.db"))


def create(conn: sqlite3.Connection) -> Path:
    """SQLite'ın yedekleme işleviyle tutarlı bir kopya alır; süreç çalışırken de güvenlidir.

    Kopya ayrı bir okuma bağlantısından alınır: ana bağlantıda açık bir işlem olsa da beklemez, yalnızca
    tamamlanmış (commit edilmiş) veriyi içerir.
    """
    target = backups_dir() / f"{PREFIX}{timeutil.local_now():%Y%m%d-%H%M%S}.db"
    partial = target.with_suffix(".db.partial")
    source_path = conn.execute("PRAGMA database_list").fetchone()[2]
    source = sqlite3.connect(source_path, timeout=30) if source_path else conn
    destination = sqlite3.connect(partial)
    try:
        source.backup(destination)
    finally:
        destination.close()
        if source is not conn:
            source.close()
    partial.replace(target)                       # yarım kalan kopya yedek sayılmaz
    return target


def prune(keep: int) -> list[Path]:
    """En yeni `keep` yedeği bırakır, eskileri siler. Silinenleri döndürür."""
    backups = list_backups()
    removed = backups[:-keep] if keep > 0 else []
    for path in removed:
        path.unlink(missing_ok=True)
    return removed


def run(conn: sqlite3.Connection, cfg: Config) -> Path:
    """Yedek alır, eskileri temizler ve günün yedeğinin alındığını kaydeder."""
    path = create(conn)
    removed = prune(cfg.settings.backup.keep)
    repo_misc.set_setting(conn, LAST_DATE_KEY, timeutil.local_date().isoformat())
    logger.info("yedek alındı: %s (%s eski yedek silindi)", path.name, len(removed))
    return path


def run_if_due(conn: sqlite3.Connection, cfg: Config) -> Path | None:
    """Bugün yedek alınmadıysa alır. Günde bir kez çalışır; Mac kapalıysa açıldığı ilk turda yakalar."""
    if repo_misc.get_setting(conn, LAST_DATE_KEY) == timeutil.local_date().isoformat():
        return None
    try:
        return run(conn, cfg)
    except (OSError, sqlite3.Error) as exc:
        logger.error("yedek alınamadı: %s", exc)
        return None
