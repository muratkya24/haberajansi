"""SQLite bağlantısı ve şema göçü."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from haberajansi import paths, timeutil

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    """WAL kipi, yabancı anahtarlar açık, satırlar ada göre okunur."""
    target = str(path or paths.db_path())
    # isolation_level=None: işlemleri transaction() ile kendimiz yönetiriz.
    conn = sqlite3.connect(target, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Tek işlem. İç içe çağrılırsa dıştaki işleme katılır."""
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row is not None


def schema_version(conn: sqlite3.Connection) -> int:
    if not _table_exists(conn, "settings"):
        return 0
    row = conn.execute("SELECT value FROM settings WHERE key='schema_version'").fetchone()
    return int(json.loads(row["value"])) if row else 0


def _statements(sql: str) -> list[str]:
    """Betiği tek tek çalıştırılabilir deyimlere böler (executescript işlemi kendiliğinden kapatır)."""
    statements, buffer = [], ""
    for line in sql.splitlines():
        buffer += line + "\n"
        if sqlite3.complete_statement(buffer):
            if buffer.strip():
                statements.append(buffer)
            buffer = ""
    return statements


def migrate(conn: sqlite3.Connection) -> list[int]:
    """Numaralı göç dosyalarını sırayla uygular. Uygulanan numaraları döndürür."""
    applied: list[int] = []
    current = schema_version(conn)
    for file in sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql")):
        number = int(file.name[:3])
        if number <= current:
            continue
        with transaction(conn):
            for statement in _statements(file.read_text(encoding="utf-8")):
                conn.execute(statement)
            conn.execute(
                "INSERT INTO settings(key, value, updated_at) VALUES('schema_version', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (json.dumps(number), timeutil.iso()),
            )
        applied.append(number)
    return applied


def open_db(path: Path | str | None = None) -> sqlite3.Connection:
    """Bağlanır ve şemayı günceller."""
    conn = connect(path)
    migrate(conn)
    return conn
