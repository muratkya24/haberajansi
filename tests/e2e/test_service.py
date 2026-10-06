"""Süreç uçtan uca: zamanlayıcı vadesi gelen bülteni sahte Bot API sunucusuna gönderir, /bulten yanıtlanır."""
import asyncio
from contextlib import contextmanager

import pytest

from haberajansi import prefs, service
from haberajansi.bot import pairing
from haberajansi.db import repo_bulletins
from haberajansi.pipeline import run as run_mod
from tests.fake_botapi import TOKEN, FakeBotAPI

pytestmark = pytest.mark.e2e
CHAT = 777001


async def _online():
    return True


@contextmanager
def _awake():
    yield


async def test_scheduled_bulletin_reaches_telegram(conn, cfg, monkeypatch):
    api = FakeBotAPI().start()
    try:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
        cfg.settings.scheduler.tick_s = 0.05
        cfg.settings.telegram.send_interval_s = 0
        pairing.open_window(conn, 10)
        pairing.try_pair(conn, CHAT, "Murat")
        prefs.set_bulletin_time(conn, "00:00")                      # günün her anında vadesi gelmiş olur

        async def compose(ctx):
            repo_bulletins.replace_messages(conn, ctx.bulletin.id, [
                {"section": "header", "body": "<b>Günaydın</b>"}, {"section": "closing", "body": "kapanış"}])

        monkeypatch.setattr(run_mod, "STEPS", [("composed", compose)])
        stop = asyncio.Event()
        task = asyncio.create_task(service.serve(conn, cfg, stop=stop, base_url=api.base_url,
                                                 scheduler_options={"net_check": _online, "keep_awake": _awake}))
        try:
            for _ in range(500):
                await asyncio.sleep(0.02)
                if len(api.calls_of("sendMessage")) >= 2:
                    break
            api.push_message(CHAT, "/bulten")                      # bugün gönderildi: yeniden gönder sorusu
            for _ in range(500):
                await asyncio.sleep(0.02)
                if len(api.calls_of("sendMessage")) >= 3:
                    break
        finally:
            stop.set()
            assert await asyncio.wait_for(task, timeout=10) == 0
    finally:
        api.stop()
    sends = api.calls_of("sendMessage")
    assert [s["text"] for s in sends[:2]] == ["<b>Günaydın</b>", "kapanış"] and all(int(s["chat_id"]) == CHAT for s in sends)
    assert sends[2]["text"].startswith("Bugünün bülteni gönderildi") and "resend:" in str(sends[2]["reply_markup"])
    bulletin = repo_bulletins.latest(conn)
    assert bulletin.stage == "sent" and conn.execute("SELECT COUNT(*) FROM bulletins").fetchone()[0] == 1
    assert not run_mod.is_running()
