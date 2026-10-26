"""Yedekleme ve bakım (adım 14.2)."""
import sqlite3

from haberajansi import cli
from haberajansi.db import repo_misc
from haberajansi.scheduler import jobs
from haberajansi.sources.sync import sync_sources
from haberajansi.tools import backup
from tests.helpers import add_item
from tests.unit.test_scheduler import at


def test_backup_is_a_consistent_openable_copy(conn, cfg, clock, project):
    sync_sources(conn, cfg.sources)
    add_item(conn, "simonwillison", "Yedeklenecek madde")
    conn.execute("BEGIN")                                    # açık işlem yedeği bekletmez, yarım veri kopyaya girmez
    conn.execute("INSERT INTO settings(key, value, updated_at) VALUES('yarim', '1', 'x')")
    path = backup.create(conn)
    conn.execute("ROLLBACK")
    assert path.parent == project / "data" / "backups" and path.name == "haberajansi-20261005-083000.db"
    assert not list(path.parent.glob("*.partial"))
    copy = sqlite3.connect(path)
    try:
        assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert copy.execute("SELECT title FROM items").fetchone()[0] == "Yedeklenecek madde"
        assert copy.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 55
        assert copy.execute("SELECT COUNT(*) FROM settings WHERE key='yarim'").fetchone()[0] == 0
        assert copy.execute("SELECT COUNT(*) FROM stories_fts").fetchone()[0] == 0          # FTS tablosu da kopyada
    finally:
        copy.close()


def test_eighth_backup_removes_the_oldest(conn, cfg, clock):
    names = []
    for day in range(1, 8):
        at(clock, day, 9)
        names.append(backup.run(conn, cfg).name)
    assert [p.name for p in backup.list_backups()] == names and cfg.settings.backup.keep == 7
    at(clock, 8, 9)
    eighth = backup.run(conn, cfg)
    kept = [p.name for p in backup.list_backups()]
    assert len(kept) == 7 and names[0] not in kept and kept[-1] == eighth.name and kept[:-1] == names[1:]
    (backup.backups_dir() / "notlar.txt").write_text("yedek değil")                        # başka dosyaya dokunulmaz
    backup.prune(2)
    assert len(backup.list_backups()) == 2 and (backup.backups_dir() / "notlar.txt").exists()


def test_scheduled_backup_runs_once_a_day(conn, cfg, clock):
    at(clock, 5, 8, 30)
    assert "backup" in jobs.run_maintenance(conn, cfg)
    for minute in (31, 32, 59):
        at(clock, 5, 8, minute)
        assert "backup" not in jobs.run_maintenance(conn, cfg)
    assert len(backup.list_backups()) == 1 and repo_misc.get_setting(conn, backup.LAST_DATE_KEY) == "2026-10-05"
    at(clock, 6, 0, 1)
    assert "backup" in jobs.run_maintenance(conn, cfg)
    at(clock, 9, 14)                                        # üç gün kapalı kaldı: tek yedek
    assert "backup" in jobs.run_maintenance(conn, cfg) and "backup" not in jobs.run_maintenance(conn, cfg)
    assert len(backup.list_backups()) == 3


def test_failed_backup_does_not_stop_the_scheduler(conn, cfg, clock, monkeypatch):
    def broken(conn):
        raise OSError("disk dolu")

    monkeypatch.setattr(backup, "create", broken)
    assert "backup" not in jobs.run_maintenance(conn, cfg)
    assert repo_misc.get_setting(conn, backup.LAST_DATE_KEY) is None           # sonraki turda yeniden denenir


def test_backup_command(project, clock, capsys):
    assert cli.main(["yedekle"]) == 0
    out = capsys.readouterr().out
    assert "Yedek alındı: " in out and "haberajansi-20261005-083000.db" in out and "şu an 1 yedek var" in out
    assert len(list((project / "data" / "backups").glob("*.db"))) == 1
