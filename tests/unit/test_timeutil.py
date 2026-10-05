from datetime import UTC, date, datetime

from haberajansi import timeutil


def test_turkish_date():
    assert timeutil.format_date_tr(date(2026, 10, 5)) == "5 Ekim Pazartesi"
    assert timeutil.format_date_tr(date(2026, 8, 30)) == "30 Ağustos Pazar"
    assert timeutil.format_date_tr(date(2026, 2, 3), weekday=False) == "3 Şubat"


def test_week_key():
    assert timeutil.week_key(date(2026, 10, 5)) == "2026-W41"
    assert timeutil.week_key(date(2026, 10, 4)) == "2026-W40"
    # Yıl sınırı: 1 Ocak 2027 cuma, ISO haftası 2026'nın 53. haftası.
    assert timeutil.week_key(date(2027, 1, 1)) == "2026-W53"


def test_local_date_around_midnight():
    # İstanbul UTC+3: 21:30 UTC yerelde ertesi günün 00:30'u.
    assert timeutil.local_date(datetime(2026, 10, 4, 20, 59, tzinfo=UTC)) == date(2026, 10, 4)
    assert timeutil.local_date(datetime(2026, 10, 4, 21, 30, tzinfo=UTC)) == date(2026, 10, 5)
    assert timeutil.week_key(datetime(2026, 10, 4, 21, 30, tzinfo=UTC)) == "2026-W41"


def test_week_start_is_local_monday():
    start = timeutil.week_start(date(2026, 10, 8))
    assert start == datetime(2026, 10, 4, 21, 0, tzinfo=UTC)


def test_iso_roundtrip():
    dt = datetime(2026, 10, 5, 5, 0, 7, tzinfo=UTC)
    assert timeutil.iso(dt) == "2026-10-05T05:00:07Z"
    assert timeutil.parse_iso("2026-10-05T05:00:07Z") == dt
    assert timeutil.parse_iso("2026-10-05T08:00:07+03:00") == dt
    assert timeutil.parse_iso("bozuk") is None
    assert timeutil.parse_iso(None) is None


def test_duration_format():
    assert timeutil.format_duration(0) == "00:00"
    assert timeutil.format_duration(1100) == "18:20"
    assert timeutil.format_duration(3725) == "1:02:05"


def test_parse_hhmm():
    assert timeutil.parse_hhmm("08:30") == (8, 30)
    assert timeutil.parse_hhmm("25:00") is None
    assert timeutil.parse_hhmm("8") is None


def test_clock_can_be_replaced():
    fixed = datetime(2026, 1, 1, tzinfo=UTC)
    timeutil.set_clock(lambda: fixed)
    try:
        assert timeutil.now() == fixed
    finally:
        timeutil.set_clock(None)
    assert timeutil.now() != fixed
