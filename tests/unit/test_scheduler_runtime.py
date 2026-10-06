"""Uyku engelleme, ağ denetimi ve düzgün kapanış (adım 6.2)."""
import asyncio
import os
import signal
import subprocess
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from haberajansi.bot import pairing
from haberajansi.db import repo_bulletins
from haberajansi.pipeline import run as run_mod
from haberajansi.scheduler import caffeinate, net
from haberajansi.scheduler.loop import Scheduler, install_signal_handlers


class FakeProcess:
    def __init__(self, args, **kwargs):
        self.args, self.kwargs = args, kwargs
        self.terminated = self.killed = False
        self.hang = False

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        if self.hang:
            raise subprocess.TimeoutExpired(self.args, timeout)
        return 0

    def kill(self):
        self.killed = True


@pytest.fixture
def ready(conn, clock):
    pairing.open_window(conn, 10)
    pairing.try_pair(conn, 111, "Murat")
    clock.set(datetime(2026, 10, 5, 9, 0, tzinfo=ZoneInfo("Europe/Istanbul")))


def _steps(monkeypatch, conn, calls, *, fail=False):
    async def compose(ctx):
        calls.append("hat")
        if fail:
            raise RuntimeError("bozuk")
        repo_bulletins.replace_messages(conn, ctx.bulletin.id, [{"section": "header", "body": "başlık"}])

    monkeypatch.setattr(run_mod, "STEPS", [("composed", compose)])


def test_keep_awake_starts_and_stops_process():
    started = []

    def popen(args, **kwargs):
        started.append(FakeProcess(args, **kwargs))
        return started[-1]

    with caffeinate.keep_awake(which=lambda name: "/usr/bin/caffeinate", popen=popen) as process:
        assert process.args == ["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())] and not process.terminated
    assert process.terminated and not process.killed
    with pytest.raises(RuntimeError):                                       # hata durumunda da sonlandırılır
        with caffeinate.keep_awake(which=lambda name: "/usr/bin/caffeinate", popen=popen) as process:
            process.hang = True
            raise RuntimeError("hat düştü")
    assert process.terminated and process.killed
    with caffeinate.keep_awake(which=lambda name: None, popen=popen) as nothing:   # ikili yok
        assert nothing is None
    assert len(started) == 2

    def broken(args, **kwargs):
        raise OSError("çalıştırılamadı")

    with caffeinate.keep_awake(which=lambda name: "/x", popen=broken) as nothing:
        assert nothing is None


async def test_pipeline_runs_inside_keep_awake(conn, cfg, messenger, ready, monkeypatch):
    events, calls = [], []

    @contextmanager
    def awake():
        events.append("başladı")
        try:
            yield
        finally:
            events.append("bitti")

    _steps(monkeypatch, conn, events)
    scheduler = Scheduler(conn, cfg, lambda: messenger, net_check=_yes, keep_awake=awake)
    assert await scheduler.tick()
    await scheduler.wait_idle()
    assert events == ["başladı", "hat", "bitti"]

    async def boom(*args, **kwargs):
        calls.append(1)
        raise RuntimeError("beklenmeyen")

    monkeypatch.setattr(run_mod, "run_daily", boom)
    events.clear()
    assert scheduler.start_bulletin()
    await scheduler.wait_idle()
    assert events == ["başladı", "bitti"] and calls == [1]                 # hata durumunda da bırakılır


async def _yes():
    return True


async def test_offline_does_not_start_and_retries_after_five_minutes(conn, cfg, messenger, ready, clock, monkeypatch):
    calls, checks = [], []
    state = {"online": False}

    async def check():
        checks.append(1)
        return state["online"]

    _steps(monkeypatch, conn, calls)
    scheduler = Scheduler(conn, cfg, lambda: messenger, net_check=check, keep_awake=_no_sleep_guard)
    assert not await scheduler.tick() and calls == [] and len(checks) == 1   # çevrimdışı: hat başlamaz
    assert repo_bulletins.latest(conn) is None
    clock.advance(minutes=1)
    assert not await scheduler.tick() and len(checks) == 1                   # 5 dakika dolmadan yeniden bakılmaz
    state["online"] = True
    clock.advance(minutes=3)
    assert not await scheduler.tick() and len(checks) == 1
    clock.advance(minutes=1)
    assert await scheduler.tick() and len(checks) == 2                       # 5 dakika sonra yeniden denenir
    await scheduler.wait_idle()
    assert calls == ["hat"] and repo_bulletins.latest(conn).stage == "sent"


@contextmanager
def _no_sleep_guard():
    yield


async def test_net_check_connects_without_sending(unused_tcp_port):
    server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", unused_tcp_port)
    async with server:
        assert await net.online([f"127.0.0.1:{unused_tcp_port}"], 2)
        assert await net.online(["bozuk-girdi", f"127.0.0.1:{unused_tcp_port}"], 2)
    assert not await net.online([f"127.0.0.1:{unused_tcp_port}"], 1)        # sunucu kapandı
    assert not await net.online([], 1)


@pytest.fixture
def unused_tcp_port():
    import socket
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def test_shutdown_signal_keeps_stage_and_restart_resumes(conn, cfg, messenger, ready, monkeypatch):
    calls: list[str] = []
    blocked = asyncio.Event()
    release = asyncio.Event()

    def step(name, *, block=False):
        async def run(ctx):
            calls.append(name)
            if block and not release.is_set():
                blocked.set()
                await asyncio.Event().wait()                                 # kapanışa kadar sürer
            if name == "composed":
                repo_bulletins.replace_messages(conn, ctx.bulletin.id, [{"section": "header", "body": "başlık"}])
        return run

    monkeypatch.setattr(run_mod, "STEPS", [("fetched", step("fetched")), ("digested", step("digested", block=True)),
                                           ("composed", step("composed"))])
    scheduler = Scheduler(conn, cfg, lambda: messenger, net_check=_yes, keep_awake=_no_sleep_guard)
    stop = asyncio.Event()
    remove = install_signal_handlers(stop)
    try:
        loop_task = asyncio.create_task(scheduler.run(stop))
        await asyncio.wait_for(blocked.wait(), timeout=5)
        os.kill(os.getpid(), signal.SIGTERM)                                 # kapanış sinyali
        await asyncio.wait_for(loop_task, timeout=5)                         # yoklama durur
        await scheduler.shutdown()                                           # çalışan hat iptal edilir
    finally:
        remove()
    assert stop.is_set() and not run_mod.is_running() and not scheduler.busy()
    bulletin = repo_bulletins.latest(conn)
    assert bulletin.stage == "fetched" and calls == ["fetched", "digested"] and messenger.sent == []

    release.set()                                                            # süreç yeniden başladı
    again = Scheduler(conn, cfg, lambda: messenger, net_check=_yes, keep_awake=_no_sleep_guard)
    assert await again.tick()
    await again.wait_idle()
    assert calls == ["fetched", "digested", "digested", "composed"]          # kaldığı aşamadan sürer
    resumed = repo_bulletins.latest(conn)
    assert resumed.id == bulletin.id and resumed.stage == "sent" and len(messenger.sent) == 1
