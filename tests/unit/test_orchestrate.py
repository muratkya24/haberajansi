from datetime import UTC, datetime, timedelta

import httpx

from haberajansi import cli
from haberajansi.db import repo_items, repo_sources
from haberajansi.pipeline.window import compute_window
from haberajansi.sources import registry
from haberajansi.sources.http import HttpClient
from haberajansi.sources.orchestrate import (FAILED, NOT_MODIFIED, OK, fetch_sources, followed_site_keys,
                                             select_sources)
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_bytes

NOW = datetime(2026, 10, 5, 20, 0, tzinfo=UTC)          # kayıtların alındığı akşam
ROUTES = {
    "simonwillison.net": "feed_simonwillison.xml",
    "lobste.rs": "feed_lobsters.xml",
    "webrazzi.com": "feed_webrazzi.xml",
    "hn.algolia.com": "hn_search.json",
    "huggingface.co": "hf_daily_papers.json",
    "www.youtube.com": "youtube_aiengineer.xml",
}
KEYS = ("simonwillison", "lobsters-ai", "webrazzi-yz", "hackernews", "hf-papers", "yt-aiengineer")


def make_http(cfg, *, broken=(), etags=False):
    def handler(request):
        host = request.url.host
        if host in broken:
            return httpx.Response(503)
        if etags and request.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(200, content=fixture_bytes(ROUTES[host]), headers={"etag": '"v1"'})
    return HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler))


def pick(conn, keys=KEYS):
    return [s for s in select_sources(conn) if s.key in keys]


async def run(conn, cfg, **kwargs):
    http_kwargs = {k: kwargs.pop(k) for k in ("broken", "etags") if k in kwargs}
    keys = kwargs.pop("keys", KEYS)
    async with make_http(cfg, **http_kwargs) as http:
        return await fetch_sources(conn, cfg, compute_window(conn, cfg.settings), sources=pick(conn, keys),
                                   http=http, **kwargs)


def test_registry_knows_daily_kinds():
    assert registry.kinds() == ["hackernews", "hf_papers", "reddit", "rss", "sitemap", "youtube"]
    assert registry.get_fetcher("openrouter") is None


def test_window_first_run_and_after_bulletin(conn, cfg, clock):
    clock.set(NOW)
    window = compute_window(conn, cfg.settings)
    assert window.first_run and window.end == NOW and window.start == NOW - timedelta(hours=48)
    conn.execute("INSERT INTO bulletins(kind, period_key, window_start, window_end, stage, started_at) "
                 "VALUES('daily', '2026-10-05', '2026-10-04T05:00:00Z', '2026-10-05T05:00:00Z', 'sent', 'x')")
    conn.execute("INSERT INTO bulletins(kind, period_key, window_start, window_end, stage, dry_run, started_at) "
                 "VALUES('daily', '2026-10-05', '2026-10-04T05:00:00Z', '2026-10-05T19:00:00Z', 'composed', 1, 'x')")
    window = compute_window(conn, cfg.settings)
    assert not window.first_run and window.start == datetime(2026, 10, 5, 5, 0, tzinfo=UTC)
    clock.advance(days=20)                                  # uzun aradan sonra pencere 7 günü geçmez
    window = compute_window(conn, cfg.settings)
    assert window.end - window.start == timedelta(days=7)


async def test_one_failure_does_not_stop_others(conn, cfg, clock):
    clock.set(NOW)
    sync_sources(conn, cfg.sources)
    report = await run(conn, cfg, broken=("lobste.rs",))
    by_key = {o.source.key: o for o in report.outcomes}
    assert by_key["lobsters-ai"].status == FAILED and by_key["lobsters-ai"].error == "HTTP 503"
    assert all(by_key[k].status == OK and by_key[k].item_count > 0 for k in KEYS if k != "lobsters-ai")
    assert report.stats()["sources_failed"] == 1 and report.stats()["sources_ok"] == 5
    assert len(report.new_item_ids) == conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] > 80
    assert report.notices == ["Bugün 1 kaynak çekilemedi, bülten eldekilerle hazırlandı."]
    failed = repo_sources.get_by_key(conn, "lobsters-ai")
    assert failed.fail_streak_days == 1 and failed.last_error == "HTTP 503" and failed.last_ok_at is None
    good = repo_sources.get_by_key(conn, "simonwillison")
    assert good.last_ok_at and good.etag == '"v1"' and good.last_item_at.startswith("2026-10-0")


async def test_first_run_marks_old_items_as_backfill(conn, cfg, clock):
    clock.set(NOW)
    sync_sources(conn, cfg.sources)
    report = await run(conn, cfg, keys=("simonwillison",))
    cutoff = "2026-10-03T20:00:00Z"
    rows = conn.execute("SELECT published_at, is_backfill FROM items").fetchall()
    assert len(rows) == 30
    assert all(bool(r["is_backfill"]) == (r["published_at"] < cutoff) for r in rows)
    assert 0 < report.outcomes[0].backfill < 30


async def test_second_run_adds_nothing(conn, cfg, clock):
    clock.set(NOW)
    sync_sources(conn, cfg.sources)
    first = await run(conn, cfg)
    count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    second = await run(conn, cfg, etags=True)
    assert len(first.new_item_ids) == count and second.new_item_ids == []
    assert conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == count
    statuses = {o.source.key: o.status for o in second.outcomes}
    assert statuses["simonwillison"] == NOT_MODIFIED and statuses["hackernews"] == OK
    assert repo_sources.get_by_key(conn, "simonwillison").etag == '"v1"'       # 304 doğrulayıcıyı silmez


async def test_late_items_enter_unless_older_than_seven_days(conn, cfg, clock):
    clock.set(NOW)
    sync_sources(conn, cfg.sources)
    # Kaynak daha önce çekilmiş: geç fark edilen yazı bültene girer, çok eskisi girmez.
    conn.execute("UPDATE sources SET last_ok_at='2026-10-04T05:00:00Z' WHERE key='simonwillison'")
    await run(conn, cfg, keys=("simonwillison",))
    cutoff = "2026-09-26T20:00:00Z"                        # pencere başlangıcı (3 Ekim 20:00) eksi 7 gün
    rows = conn.execute("SELECT published_at, is_backfill FROM items").fetchall()
    assert all(bool(r["is_backfill"]) == (r["published_at"] < cutoff) for r in rows)
    assert any(not r["is_backfill"] and r["published_at"] < "2026-10-03T20:00:00Z" for r in rows)


async def test_health_counter_once_per_day_and_reset(conn, cfg, clock):
    clock.set(NOW)
    sync_sources(conn, cfg.sources)
    key = ("lobsters-ai",)
    clock.set(NOW - timedelta(hours=8))                     # yerel gün ortası
    for advance_days, expected in ((0, 1), (0, 1), (1, 2), (1, 3)):   # aynı gün iki deneme, sonra iki gün daha
        clock.advance(days=advance_days)
        report = await run(conn, cfg, keys=key, broken=("lobste.rs",))
        assert repo_sources.get_by_key(conn, "lobsters-ai").fail_streak_days == expected
    assert "1 kaynak 3 gündür yanıt vermiyor (Lobsters)." in report.notices
    await run(conn, cfg, keys=key)
    source = repo_sources.get_by_key(conn, "lobsters-ai")
    assert source.fail_streak_days == 0 and source.last_error is None and source.last_ok_at


async def test_failure_after_success_same_day_is_not_counted(conn, cfg, clock):
    clock.set(NOW)
    sync_sources(conn, cfg.sources)
    clock.set(NOW - timedelta(hours=8))                     # yerel gün ortası, gece yarısından uzak
    await run(conn, cfg, keys=("lobsters-ai",))
    clock.advance(hours=1)
    await run(conn, cfg, keys=("lobsters-ai",), broken=("lobste.rs",))
    assert repo_sources.get_by_key(conn, "lobsters-ai").fail_streak_days == 0


async def test_dry_check_saves_nothing(conn, cfg, clock):
    clock.set(NOW)
    sync_sources(conn, cfg.sources)
    report = await run(conn, cfg, broken=("lobste.rs",), save=False)
    assert sum(o.item_count for o in report.outcomes) > 80 and report.new_item_ids == []
    assert conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM sources WHERE last_fetch_at IS NOT NULL").fetchone()[0] == 0


def test_followed_site_keys(conn, cfg):
    sync_sources(conn, cfg.sources)
    keys = followed_site_keys(repo_sources.list_sources(conn), cfg.settings.discovery.generic_sites)
    assert {"simonwillison.net", "openai.com", "anthropic.com", "github.com/anthropics", "deepmind.google"} <= keys
    assert not {"youtube.com", "reddit.com", "huggingface.co", "hn.algolia.com"} & keys


def test_cli_lists_sources(project, capsys):
    assert cli.main(["kaynaklar", "liste"]) == 0
    out = capsys.readouterr().out
    assert "simonwillison" in out and "55 kaynak." in out


def test_items_keep_source_language(conn, cfg):
    sync_sources(conn, cfg.sources)
    source = repo_sources.get_by_key(conn, "webrazzi-yz")
    assert source.lang == "tr" and repo_items.known_external_ids(conn, source.id) == set()


def test_registry_loads_every_fetcher_even_if_one_was_imported_first(monkeypatch):
    """Yalnızca RSS çekicisi başka yoldan içe aktarılmışken diğer türler de bulunur."""
    import sys

    from haberajansi import sources as package
    from haberajansi.sources import registry, rss

    for name in ("hackernews", "hf_papers", "reddit", "sitemap", "youtube"):
        monkeypatch.delitem(sys.modules, f"haberajansi.sources.{name}")
        monkeypatch.delattr(package, name)
    monkeypatch.setattr(registry, "_FACTORIES", {"rss": rss.RssFetcher})
    monkeypatch.setattr(registry, "_instances", {})
    assert registry.get_fetcher("reddit") is not None and registry.get_fetcher("hackernews") is not None
    assert {"rss", "reddit", "hackernews", "youtube", "sitemap", "hf_papers"} <= set(registry.kinds())
