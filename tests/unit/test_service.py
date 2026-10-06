"""calistir komutu ve süreç modülü (adım 6.3)."""
import asyncio
import plistlib
import subprocess
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from haberajansi import cli, service
from haberajansi.bot import app as bot_app
from haberajansi.bot import render
from haberajansi.db import repo_bulletins
from haberajansi.pipeline import run as run_mod
from haberajansi.scheduler import jobs
from haberajansi.scheduler.lock import InstanceLock
from tests.conftest import REPO


async def _online():
    return True


@contextmanager
def _awake():
    yield


OPTIONS = {"net_check": _online, "keep_awake": _awake}


def test_serve_without_token_is_clear_error(project, capsys):
    assert cli.main(["calistir"]) == 1
    out = capsys.readouterr().out
    assert "Telegram belirteci yok" in out and "TELEGRAM_BOT_TOKEN" in out
    assert not InstanceLock().path.read_text().strip() or InstanceLock().acquire()      # kilit bırakıldı


def test_second_instance_exits(project, capsys):
    with InstanceLock():
        assert cli.main(["calistir", "--sahte-telegram", "--sahte-model"]) == 1
        assert capsys.readouterr().out.strip() == render.cli_already_running()
        assert cli.main(["bulten"]) == 1                                                  # gerçek gönderim de yapılmaz
        assert "Bot şu an çalışıyor" in capsys.readouterr().out


async def test_fake_telegram_runs_dry_bulletin_once(conn, cfg, clock, fake_llm, monkeypatch, project):
    clock.set(datetime(2026, 10, 5, 9, 0, tzinfo=ZoneInfo("Europe/Istanbul")))
    calls = []

    async def compose(ctx):
        calls.append(ctx.dry_run)
        repo_bulletins.replace_messages(conn, ctx.bulletin.id, [{"section": "header", "body": "başlık"}])

    monkeypatch.setattr(run_mod, "STEPS", [("composed", compose)])
    assert jobs.daily_due(conn, cfg, dry_run=True) and not jobs.daily_due(conn, cfg)     # sahip yok: gerçek bülten yok
    stop = asyncio.Event()
    task = asyncio.create_task(service.serve(conn, cfg, fake_telegram=True, stop=stop, scheduler_options=OPTIONS))
    for _ in range(200):
        await asyncio.sleep(0.01)
        if (project / "out" / "bulten-2026-10-05.html").is_file() and not run_mod.is_running():
            break
    stop.set()
    assert await asyncio.wait_for(task, timeout=5) == 0
    assert calls == [True]                                                               # kuru çalıştı
    assert repo_bulletins.latest(conn) is None                                           # gerçek bülten kaydı yok
    assert not jobs.daily_due(conn, cfg, dry_run=True)                                   # aynı gün yeniden çalışmaz
    assert conn.execute("SELECT COUNT(*) FROM stories WHERE delivered_tier IS NOT NULL").fetchone()[0] == 0


async def test_serve_waits_when_telegram_is_unreachable(conn, cfg, clock, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:SAHTE")
    cfg.settings.scheduler.startup_retry_s = 0.01
    attempts = []

    class OfflineBot:
        def __init__(self, *args, **kwargs):
            attempts.append(1)

        async def start(self):
            raise bot_app.BotOffline("NetworkError")

        async def stop(self):
            return None

    monkeypatch.setattr(service, "TelegramBot", OfflineBot)
    stop = asyncio.Event()
    task = asyncio.create_task(service.serve(conn, cfg, stop=stop, scheduler_options=OPTIONS))
    while len(attempts) < 3:
        await asyncio.sleep(0.01)
    stop.set()
    assert await asyncio.wait_for(task, timeout=5) == 0                                  # süreç düşmez, bekler


def test_launchd_template_renders_valid_plist(tmp_path):
    template = (REPO / "scripts" / "com.haberajansi.bot.plist.template").read_text(encoding="utf-8")
    text = template.replace("__PROJECT_DIR__", "/Users/biri/proje").replace("__PYTHON__", "/Users/biri/proje/.venv/bin/python")
    target = tmp_path / "com.haberajansi.bot.plist"
    target.write_text(text, encoding="utf-8")
    assert subprocess.run(["plutil", "-lint", str(target)], capture_output=True).returncode == 0
    data = plistlib.loads(text.encode())
    assert data["ProgramArguments"] == ["/Users/biri/proje/.venv/bin/python", "-m", "haberajansi", "calistir"]
    assert data["RunAtLoad"] is True and data["KeepAlive"] is True and data["WorkingDirectory"] == "/Users/biri/proje"
    assert data["StandardOutPath"] == data["StandardErrorPath"] == "/Users/biri/proje/logs/launchd.log"
    assert "__" not in text.split("-->")[1]
    for name in ("install_launchd.sh", "uninstall_launchd.sh"):
        script = REPO / "scripts" / name
        assert subprocess.run(["bash", "-n", str(script)], capture_output=True).returncode == 0
        assert script.stat().st_mode & 0o111
    install = (REPO / "scripts" / "install_launchd.sh").read_text(encoding="utf-8")
    assert install.index('"$ONLY_RENDER" == 1') < install.index("launchctl bootstrap")   # --uret hiçbir şey kurmaz


def test_serving_banner():
    text = render.cli_serving(fake_telegram=False, fake_model=False, bulletin_time="08:00", paired=False)
    assert "Durdurmak için Ctrl-C" in text and "eslestir" in text
    assert "sahte model" in render.cli_serving(fake_telegram=True, fake_model=True, bulletin_time="08:00", paired=False)
