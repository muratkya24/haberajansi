"""Zamanlayıcı ve tek örnek kilidi: sahte saatle (adım 6.1)."""
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from haberajansi import prefs, timeutil
from haberajansi.bot import pairing
from haberajansi.db import repo_bulletins
from haberajansi.pipeline import run as run_mod
from haberajansi.scheduler import jobs
from haberajansi.scheduler.lock import AlreadyRunning, InstanceLock, is_held
from haberajansi.scheduler.loop import Scheduler


def at(clock, day, hour, minute=0):
    """Saati İstanbul yerel saatiyle ayarlar (UTC+3)."""
    clock.set(datetime(2026, 10, day, hour, minute, tzinfo=ZoneInfo("Europe/Istanbul")))


@pytest.fixture
def owner(conn, clock):
    pairing.open_window(conn, 10)
    pairing.try_pair(conn, 111, "Murat")


@pytest.fixture
def runs(monkeypatch, conn):
    """Hattın aşamalarını tek adımlık bir sahteyle değiştirir; her çalıştırmayı kaydeder."""
    calls = []

    async def compose(ctx):
        calls.append(ctx.bulletin.period_key)
        repo_bulletins.replace_messages(conn, ctx.bulletin.id, [{"section": "header", "body": "başlık"}])

    monkeypatch.setattr(run_mod, "STEPS", [("composed", compose)])
    return calls


async def _online():
    return True


@contextmanager
def _awake():
    yield


def make(conn, cfg, messenger):
    """Ağa çıkmayan ve caffeinate çalıştırmayan zamanlayıcı."""
    return Scheduler(conn, cfg, lambda: messenger, net_check=_online, keep_awake=_awake)


@pytest.fixture
def scheduler(conn, cfg, messenger, owner, runs):
    return make(conn, cfg, messenger)


async def _tick(scheduler):
    started = await scheduler.tick()
    await scheduler.wait_idle()
    return started


async def test_runs_once_after_bulletin_time(scheduler, clock, runs, messenger, conn):
    at(clock, 5, 7, 59)
    assert not await _tick(scheduler) and runs == []                      # saatten önce çalışmaz
    at(clock, 5, 8, 0)
    assert await _tick(scheduler) and runs == ["2026-10-05"]              # saatten sonra bir kez
    assert [m.text for m in messenger.sent] == ["başlık"]
    at(clock, 5, 8, 1)
    assert not await _tick(scheduler)                                      # sonraki dakikada yeniden çalışmaz
    at(clock, 5, 23, 59)
    assert not await _tick(scheduler) and runs == ["2026-10-05"]
    at(clock, 6, 0, 30)
    assert not await _tick(scheduler)                                      # ertesi gün, saatten önce
    at(clock, 6, 8, 5)
    assert await _tick(scheduler) and runs == ["2026-10-05", "2026-10-06"]
    assert scheduler.ticks == 6


async def test_catches_up_after_sleep(scheduler, clock, runs):
    at(clock, 5, 2, 0)
    assert not await _tick(scheduler)
    clock.advance(hours=9)                                                 # Mac uyudu, 11:00'de uyandı
    assert await _tick(scheduler) and runs == ["2026-10-05"]              # ilk denetimde çalışır


async def test_three_days_off_gives_single_bulletin_with_wide_window(scheduler, clock, runs, conn):
    at(clock, 5, 8, 0)
    await _tick(scheduler)
    first = repo_bulletins.latest(conn)
    clock.advance(days=3, hours=2)                                         # üç gün kapalı, 8 Ekim 10:00
    assert await _tick(scheduler)
    assert not await _tick(scheduler)
    assert runs == ["2026-10-05", "2026-10-08"]                            # kaçan günler için ayrı bülten yok
    last = repo_bulletins.latest(conn)
    assert last.window_start == first.window_end
    hours = (timeutil.parse_iso(last.window_end) - timeutil.parse_iso(last.window_start)).total_seconds() / 3600
    assert hours == pytest.approx(74)
    assert conn.execute("SELECT COUNT(*) FROM bulletins").fetchone()[0] == 2


async def test_paused_or_unpaired_does_not_run(conn, cfg, messenger, clock, runs):
    scheduler = make(conn, cfg, messenger)
    at(clock, 5, 9)
    assert not await _tick(scheduler) and not jobs.daily_due(conn, cfg)     # sahip yok
    pairing.open_window(conn, 10)
    pairing.try_pair(conn, 111, "Murat")
    prefs.set_paused(conn, True)
    assert not await _tick(scheduler)                                       # duraklatılmış
    assert scheduler.start_bulletin()                                       # /bulten duraklatılmışken de çalışır
    await scheduler.wait_idle()
    assert runs == ["2026-10-05"]
    prefs.set_paused(conn, False)
    assert not await _tick(scheduler)                                       # bugün gönderildi


async def test_changed_time_is_respected(scheduler, clock, runs, conn):
    prefs.set_bulletin_time(conn, "21:30")
    at(clock, 5, 12)
    assert not await _tick(scheduler)
    at(clock, 5, 21, 30)
    assert await _tick(scheduler) and runs == ["2026-10-05"]
    assert jobs.time_passed("08:00") and not jobs.time_passed("bozuk")


async def test_unfinished_bulletin_is_retried_but_failed_is_not(conn, cfg, messenger, owner, clock, monkeypatch):
    calls = []

    async def broken(ctx):
        calls.append(1)
        raise RuntimeError("bozuk")

    monkeypatch.setattr(run_mod, "STEPS", [("fetched", broken)])
    scheduler = make(conn, cfg, messenger)
    at(clock, 5, 9)
    for minute in range(5):                                                 # her dakika yeniden denenir
        at(clock, 5, 9, minute)
        await _tick(scheduler)
    assert len(calls) == 3 and repo_bulletins.latest(conn).stage == "failed"   # üçüncüden sonra durur
    assert sum("hazırlayamadım" in m.text for m in messenger.sent) == 1
    assert scheduler.start_bulletin() and not scheduler.start_bulletin()    # elle yeniden deneme; ikincisi meşgul
    await scheduler.wait_idle()
    assert len(calls) == 4


async def test_busy_scheduler_does_not_start_second_run(scheduler, clock, monkeypatch):
    at(clock, 5, 9)
    monkeypatch.setattr(run_mod, "_running", True)                          # başka bir hat (kuru çalıştırma) sürüyor
    assert not await _tick(scheduler) and not scheduler.start_bulletin()


def test_second_instance_cannot_take_lock(project):
    first = InstanceLock()
    assert first.acquire() and first.acquire()
    assert first.path == project / "data" / "haberajansi.lock" and first.path.read_text().strip().isdigit()
    assert is_held()
    with pytest.raises(AlreadyRunning):
        with InstanceLock():
            pass
    first.release()
    assert not is_held()
    with InstanceLock() as again:
        assert not InstanceLock().acquire()
    again.release()                                                         # iki kez bırakmak sorun değil


async def test_short_memory_feeds_are_polled_between_bulletins(conn, cfg, messenger, owner, runs, clock, monkeypatch):
    """poll_hours seçeneği olan akışlar (Techmeme, The Verge) bültenler arasında ayrıca çekilir (27 Ekim 2026)."""
    from haberajansi.db import repo_sources
    from haberajansi.sources import orchestrate
    from haberajansi.sources.sync import sync_sources

    sync_sources(conn, cfg.sources)
    fetched = []

    async def fake_fetch(conn_, cfg_, window, *, sources=None, **kwargs):
        fetched.append(sorted(s.key for s in sources))
        for source in sources:
            repo_sources.record_success(conn, source.id, etag=None, last_modified=None, last_item_at=None)

    monkeypatch.setattr(orchestrate, "fetch_sources", fake_fetch)
    scheduler = make(conn, cfg, messenger)
    at(clock, 5, 2)                                                         # bülten saatinden önce
    assert [s.key for s in jobs.poll_due(conn)] == ["techmeme", "theverge-ai"]
    assert await _tick(scheduler) and fetched == [["techmeme", "theverge-ai"]] and runs == []
    assert not await _tick(scheduler) and jobs.poll_due(conn) == []         # 3 saat dolmadan yeniden çekilmez
    at(clock, 5, 5, 1)
    assert await _tick(scheduler) and len(fetched) == 2
    prefs.set_paused(conn, True)
    at(clock, 5, 7)
    assert jobs.poll_due(conn) == [] and not await _tick(scheduler)         # duraklatılmış bültende çekim de yok
    prefs.set_paused(conn, False)
    at(clock, 5, 8, 1)
    assert await _tick(scheduler) and runs == ["2026-10-05"] and len(fetched) == 2   # bülten önce gelir
