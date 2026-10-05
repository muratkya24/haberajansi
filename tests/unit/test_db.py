from haberajansi import db
from haberajansi.db import repo_misc

TABLES = {"settings", "sources", "stories", "items", "story_state", "bulletins", "bulletin_entries",
          "bulletin_messages", "events", "tag_weights", "llm_calls", "try_tasks", "video_notes",
          "discussions", "link_mentions", "candidates", "model_snapshots", "learning_paths", "qa_log",
          "stories_fts"}


def _schema(conn):
    return conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()


def test_migrate_is_idempotent(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    numbers = sorted(int(f.name[:3]) for f in db.MIGRATIONS_DIR.glob('*.sql'))
    assert db.migrate(conn) == numbers
    before = [tuple(r) for r in _schema(conn)]
    assert db.migrate(conn) == []
    assert [tuple(r) for r in _schema(conn)] == before
    assert db.schema_version(conn) == numbers[-1]


def test_all_tables_exist(tmp_path):
    conn = db.open_db(tmp_path / "t.db")
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert TABLES <= names


def test_pragmas(tmp_path):
    conn = db.open_db(tmp_path / "t.db")
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_fts_ignores_diacritics(tmp_path):
    conn = db.open_db(tmp_path / "t.db")
    conn.execute("INSERT INTO stories_fts(rowid, title, title_tr) VALUES(7, 'AI news', 'Yapay zekâ haberi')")
    rows = conn.execute("SELECT rowid FROM stories_fts WHERE stories_fts MATCH ?", ('"zeka"',)).fetchall()
    assert [r["rowid"] for r in rows] == [7]


def test_settings_json_roundtrip(tmp_path):
    conn = db.open_db(tmp_path / "t.db")
    assert repo_misc.get_setting(conn, "focus_tags", []) == []
    repo_misc.set_setting(conn, "focus_tags", ["rag", "dağıtım"])
    repo_misc.set_setting(conn, "focus_tags", ["rag"])
    assert repo_misc.get_setting(conn, "focus_tags") == ["rag"]
    repo_misc.delete_setting(conn, "focus_tags")
    assert repo_misc.get_setting(conn, "focus_tags") is None


def test_transaction_rolls_back(tmp_path):
    conn = db.open_db(tmp_path / "t.db")
    try:
        with db.transaction(conn):
            repo_misc.set_setting(conn, "paused", True)
            raise RuntimeError("deneme")
    except RuntimeError:
        pass
    assert repo_misc.get_setting(conn, "paused") is None
    with db.transaction(conn):
        with db.transaction(conn):
            repo_misc.set_setting(conn, "paused", True)
    assert repo_misc.get_setting(conn, "paused") is True
