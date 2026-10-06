"""Haftalık hat ve zamanlama: sahte saatle (adım 10.1)."""
from datetime import timedelta

import pytest

from haberajansi import cli, prefs, timeutil
from haberajansi.bot import commands, render
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_llm
from haberajansi.scheduler import jobs
from haberajansi.weekly import run as weekly_run
from tests.unit.test_scheduler import _tick, at, make, owner, runs  # noqa: F401


@pytest.fixture(autouse=True)
def local_sections(monkeypatch):
    """Bu testler haftalık kaynak çeken bölümleri (model durumu, yükselen depolar) dışarıda bırakır."""
    monkeypatch.setattr(weekly_run, "SECTION_ORDER", ("top10", "karne"))


@pytest.fixture
def scheduler(conn, cfg, messenger, owner, runs):  # noqa: F811
    return make(conn, cfg, messenger)


def sent_daily(conn, stories=100):
    """Şu anki saatte gönderilmiş bir günlük bülten kaydı."""
    now = timeutil.now()
    bulletin = repo_bulletins.create(conn, kind="daily", period_key=timeutil.local_date().isoformat(), dry_run=False,
                                     window_start=timeutil.iso(now - timedelta(days=1)), window_end=timeutil.iso(now))
    repo_bulletins.update_stats(conn, bulletin, stories=stories)
    repo_bulletins.set_stage(conn, bulletin, "sent")
    repo_bulletins.set_sent(conn, bulletin)
    return bulletin


def weeklies(conn):
    rows = conn.execute("SELECT id FROM bulletins WHERE kind='weekly' AND dry_run=0 ORDER BY id").fetchall()
    return [repo_bulletins.get(conn, r["id"]) for r in rows]


def headers(messenger):
    return [m.text for m in messenger.sent if m.text.startswith("<b>Haftalık rapor")]


def test_last_slot_and_period(clock):
    slot = timeutil.last_weekly_slot
    moment = timeutil.now()                                         # 5 Ekim Pazartesi 08:30
    assert timeutil.iso(slot("sunday", "10:00", moment)) == "2026-10-04T07:00:00Z"
    assert timeutil.iso(slot("monday", "08:00", moment)) == "2026-10-05T05:00:00Z"
    assert timeutil.iso(slot("monday", "09:00", moment)) == "2026-09-28T06:00:00Z"
    assert timeutil.week_key(slot("sunday", "10:00", moment)) == "2026-W40"


async def test_runs_once_after_sunday_ten(scheduler, conn, clock, messenger):
    at(clock, 5, 9)
    sent_daily(conn, stories=96)
    prefs.set_paused(conn, True)                                    # yalnızca haftalık rapora bakılıyor
    assert not jobs.weekly_due(conn, scheduler.cfg)                 # duraklatılmışken çalışmaz
    prefs.set_paused(conn, False)
    conn.execute("UPDATE bulletins SET period_key='2026-10-11' WHERE kind='daily'")   # pazar günü bülten yeniden çıkmasın
    at(clock, 11, 9, 59)
    assert not await _tick(scheduler) and weeklies(conn) == []     # saatinden önce çalışmaz
    at(clock, 11, 10, 1)
    assert await _tick(scheduler)
    report = weeklies(conn)[0]
    assert (report.period_key, report.stage, report.stats["early"]) == ("2026-W41", "sent", False)
    assert timeutil.to_local(timeutil.parse_iso(report.window_start)).isoformat() == "2026-10-05T00:00:00+03:00"
    assert headers(messenger) == ["<b>Haftalık rapor · 5 Ekim - 11 Ekim</b>\nBu hafta 1 bülten, 96 haber.\n"
                                  "Model sağlığı: bu hafta gerçek model çağrısı yok."]
    for minute in (2, 30):                                          # aynı hafta ikinci kez çalışmaz
        at(clock, 11, 10, minute)
        assert not await _tick(scheduler)
    at(clock, 13, 12)
    await _tick(scheduler)                                          # yalnızca o günün bülteni başlar
    await _tick(scheduler)
    assert len(weeklies(conn)) == 1 and len(headers(messenger)) == 1
    events = conn.execute("SELECT data FROM events WHERE type='bulletin_sent'").fetchall()
    assert sum('"kind": "weekly"' in e[0] for e in events) == 1


async def test_missed_sunday_is_caught_on_monday(scheduler, conn, clock, messenger, runs):  # noqa: F811
    at(clock, 6, 9)
    sent_daily(conn)
    at(clock, 12, 9)                                                # pazar günü süreç kapalıydı; pazartesi 09:00
    assert await _tick(scheduler) and runs == ["2026-10-12"]        # önce günlük bülten
    assert await _tick(scheduler)
    report = weeklies(conn)[0]
    assert (report.period_key, report.stage) == ("2026-W41", "sent")
    assert headers(messenger)[0].startswith("<b>Haftalık rapor · 5 Ekim - 12 Ekim</b>\nBu hafta 2 bülten")
    assert not await _tick(scheduler) and len(weeklies(conn)) == 1


async def test_fresh_install_does_not_send_report_for_past_week(scheduler, conn, clock):
    at(clock, 7, 9)                                                 # çarşamba; son vade 4 Ekim, o tarihten önce bülten yok
    sent_daily(conn)
    assert not jobs.weekly_due(conn, scheduler.cfg)
    assert not await _tick(scheduler) and weeklies(conn) == []


async def test_early_report_is_replaced_at_slot(conn, cfg, clock, messenger, owner):  # noqa: F811
    at(clock, 2, 9)
    sent_daily(conn)
    at(clock, 7, 12)
    first = await weekly_run.run_weekly(conn, cfg, messenger=messenger)      # geçen haftanın kaçan raporu
    assert (first.period_key, first.stats["early"]) == ("2026-W40", False)
    early = await weekly_run.run_weekly(conn, cfg, messenger=messenger)      # sonra bu haftanın erken raporu
    assert (early.period_key, early.stats["early"], early.stage) == ("2026-W41", True, "sent")
    again = await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    assert again.id == early.id and len(headers(messenger)) == 2
    assert not jobs.weekly_due(conn, cfg)
    at(clock, 11, 10, 5)                                            # vade gelince bu haftanın asıl raporu çıkar
    assert jobs.weekly_due(conn, cfg)
    final = await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    assert (final.period_key, final.stats["early"]) == ("2026-W41", False) and final.sent_at != early.sent_at
    assert len(headers(messenger)) == 3 and "5 Ekim - 11 Ekim" in headers(messenger)[-1]
    assert [b.period_key for b in weeklies(conn)] == ["2026-W40", "2026-W41"] and not jobs.weekly_due(conn, cfg)


async def test_failing_section_does_not_stop_others(conn, cfg, clock, messenger, owner, monkeypatch):  # noqa: F811
    async def broken(ctx):
        raise RuntimeError("bozuk bölüm")

    monkeypatch.setitem(weekly_run._sections, "top10", weekly_run.Section("top10", "Haftanın 10'u", enrich=broken))
    monkeypatch.setitem(weekly_run._sections, "karne", weekly_run.Section(
        "karne", "Karne", compose=lambda ctx: [weekly_run.message("karne", "<b>Karnen</b>")]))
    report = await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    assert report.stage == "sent" and report.notices == ["Haftanın 10'u bölümü hazırlanamadı."]
    assert [m.text.splitlines()[0] for m in messenger.sent] == [headers(messenger)[0].splitlines()[0], "<b>Karnen</b>"]
    assert "<i>Not: Haftanın 10'u bölümü hazırlanamadı.</i>" in headers(messenger)[0]


async def test_header_has_model_health_line(conn, cfg, clock, messenger, owner):  # noqa: F811
    for n, (role, primary, status) in enumerate([("hizli", None, "ok"), ("yedek", "kaliteli", "ok"),
                                                 ("kaliteli", None, "quota_day"), ("hizli", None, "ok")]):
        repo_llm.insert_call(conn, task="triage", role=role, provider="gemini", model=cfg.models.roles[role].model,
                             input_tokens=10, output_tokens=5, duration_ms=1, status=status, primary_role=primary)
    await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    assert "Model sağlığı: 4 çağrı, 1'i yedek modelle, kota 1 gün doldu." in headers(messenger)[0]
    assert render.weekly_health_line(182, 6, 0) == "Model sağlığı: 182 çağrı, 6'sı yedek modelle, kota dolmadı."


async def test_dry_run_writes_preview_and_does_not_block_real_report(conn, cfg, clock, messenger, owner, project):  # noqa: F811
    dry = await weekly_run.run_weekly(conn, cfg, dry_run=True)
    preview = project / "out" / f"haftalik-{dry.period_key}.html"
    assert dry.stage == "composed" and dry.finished_at and preview.is_file()
    assert "Haftalık rapor önizlemesi" in preview.read_text() and messenger.sent == []
    real = await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    assert real.stage == "sent" and real.id != dry.id


async def test_command_starts_or_offers_resend(conn, cfg, clock, messenger, owner):  # noqa: F811
    started = []
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger, start_weekly=lambda: started.append(1) or True)
    await commands.dispatch(ctx, "hafta")
    assert started == [1] and messenger.sent[-1].text == render.weekly_preparing()
    at(clock, 11, 11)
    report = await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    await commands.dispatch(ctx, "hafta")
    assert started == [1] and messenger.sent[-1].text.startswith("Bu haftanın raporu gönderildi (11 Ekim Pazar 11:00)")
    assert messenger.sent[-1].keyboard[0][0].callback_data == f"resend:{report.id}"
    await commands.dispatch(BotContext(conn=conn, cfg=cfg, messenger=messenger), "yardim")
    assert "/hafta ·" in messenger.sent[-1].text


def test_cli_dry_weekly(project, capsys, clock):
    assert cli.main(["haftalik", "--kuru", "--sahte-model"]) == 0
    out = capsys.readouterr().out
    assert "Dönem: 2026-W41" in out and "haftalik-2026-W41.html" in out


async def test_weekly_day_and_time_change_from_telegram(scheduler, conn, cfg, clock, messenger):
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    await commands.dispatch(ctx, "saat")
    assert messenger.sent[-1].text == ("Bülten saati: 08:00. Değiştirmek için: <code>/saat 08:30</code>\n"
                                       "Haftalık rapor: Pazar 10:00. Değiştirmek için: <code>/saat hafta pazar 10:00</code>")
    for bad in ("hafta", "hafta pazar", "hafta funday 10:00", "hafta cuma 25:00", "hafta cuma 10:00 fazla"):
        await commands.dispatch(ctx, "saat", bad)
        assert messenger.sent[-1].text == render.weekly_time_invalid()
    assert (prefs.weekly_day(conn, cfg), prefs.weekly_time(conn, cfg)) == ("sunday", "10:00")
    await commands.dispatch(ctx, "saat", "hafta Çarşamba 9:5")
    assert messenger.sent[-1].text == "Haftalık rapor artık Çarşamba günü saat 09:05 için planlı."
    assert (prefs.weekly_day(conn, cfg), prefs.weekly_time(conn, cfg)) == ("wednesday", "09:05")
    assert prefs.bulletin_time(conn, cfg) == "08:00"                # bülten saati değişmedi
    assert [timeutil.parse_weekday_tr(d) for d in ("sali", "SALI", "Perşembe", "cumartesi", "pazartesi", "gün")] == [
        "tuesday", "tuesday", "thursday", "saturday", "monday", None]
    # Zamanlayıcı yeni günü ve saati kullanır: çarşamba 09:04'te çalışmaz, 09:06'da çalışır, pazar yeniden çalışmaz.
    at(clock, 5, 9)
    sent_daily(conn)
    conn.execute("UPDATE bulletins SET period_key='2026-10-07' WHERE kind='daily'")
    at(clock, 7, 9, 4)
    assert not jobs.weekly_due(conn, cfg)
    at(clock, 7, 9, 6)
    assert jobs.weekly_due(conn, cfg) and await _tick(scheduler)
    assert [b.period_key for b in weeklies(conn)] == ["2026-W41"]
    assert not jobs.weekly_due(conn, cfg)
    conn.execute("UPDATE bulletins SET period_key='2026-10-11' WHERE kind='daily'")
    at(clock, 11, 10, 5)
    assert not jobs.weekly_due(conn, cfg) and len(weeklies(conn)) == 1
