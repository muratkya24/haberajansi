from haberajansi.db import repo_sources
from haberajansi.sources.sync import sync_sources


def test_first_sync_adds_all(conn, cfg):
    report = sync_sources(conn, cfg.sources)
    assert len(report.added) == 50 and not report.updated
    assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 50
    source = repo_sources.get_by_key(conn, "anthropic")
    assert source.kind == "sitemap" and source.options == {"include": ["/news/", "/engineering/"]}
    assert source.status == "active" and source.added_by == "seed" and source.weight == 1.1
    assert len(repo_sources.list_sources(conn, schedule="daily")) == 47


def test_second_sync_changes_nothing(conn, cfg):
    sync_sources(conn, cfg.sources)
    before = [tuple(r) for r in conn.execute("SELECT * FROM sources ORDER BY id")]
    report = sync_sources(conn, cfg.sources)
    assert not report.changed and report.unchanged == 50
    assert [tuple(r) for r in conn.execute("SELECT * FROM sources ORDER BY id")] == before


def test_changed_url_is_updated_and_state_kept(conn, cfg):
    sync_sources(conn, cfg.sources)
    source = repo_sources.get_by_key(conn, "simonwillison")
    repo_sources.set_status(conn, source.id, "paused")
    repo_sources.record_failure(conn, source.id, "HTTP 500", count_day=True)
    conn.execute("UPDATE sources SET feedback_adj=0.2, etag='\"e1\"', last_ok_at='2026-10-01T00:00:00Z' WHERE id=?",
                 (source.id,))
    specs = [s.model_copy(update={"url": "https://simonwillison.net/atom/entries/", "weight": 1.3})
             if s.key == "simonwillison" else s for s in cfg.sources]

    report = sync_sources(conn, specs)

    assert report.updated == {"simonwillison": ["url", "weight"]}
    after = repo_sources.get_by_key(conn, "simonwillison")
    assert after.url.endswith("/atom/entries/") and after.weight == 1.3
    assert after.status == "paused" and after.feedback_adj == 0.2
    assert after.fail_streak_days == 1 and after.last_error == "HTTP 500"
    assert after.last_ok_at == "2026-10-01T00:00:00Z"
    assert after.etag is None                                   # adres değişti, koşullu istek bilgisi sıfırlandı


def test_removed_from_file_stays_in_db(conn, cfg):
    sync_sources(conn, cfg.sources)
    report = sync_sources(conn, [s for s in cfg.sources if s.key != "lobsters-ai"])
    assert not report.changed
    assert repo_sources.get_by_key(conn, "lobsters-ai") is not None


def test_status_filter(conn, cfg):
    sync_sources(conn, cfg.sources)
    repo_sources.set_status(conn, repo_sources.get_by_key(conn, "hackernews").id, "paused")
    fetched = repo_sources.list_sources(conn, schedule="daily", statuses=repo_sources.FETCHED_STATUSES)
    assert len(fetched) == 46 and all(s.key != "hackernews" for s in fetched)
