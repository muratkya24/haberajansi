"""Zaman yardımcıları. Saat ve bekleme testlerde değiştirilebilir."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
             "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
WEEKDAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
WEEKDAY_KEYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_weekday_tr(text: str) -> str | None:
    """"salı", "Sali", "PAZAR" → tuesday, tuesday, sunday. Tanınmayan ad None."""
    wanted = text.strip().replace("İ", "i").replace("I", "ı").lower().translate(str.maketrans("çşı", "csi"))
    for key, name in zip(WEEKDAY_KEYS, WEEKDAYS_TR):
        if wanted == name.lower().translate(str.maketrans("çşı", "csi")):
            return key
    return None


def weekday_tr(key: str) -> str:
    return WEEKDAYS_TR[WEEKDAY_KEYS.index(key)]

_tz = ZoneInfo("Europe/Istanbul")


def _real_now() -> datetime:
    return datetime.now(UTC)


_clock: Callable[[], datetime] = _real_now
_sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep


def now() -> datetime:
    """Şimdiki zaman, UTC ve saat dilimi bilgili."""
    return _clock()


def set_clock(clock: Callable[[], datetime] | None) -> None:
    global _clock
    _clock = clock or _real_now


async def sleep(seconds: float) -> None:
    """asyncio.sleep sarmalayıcısı. Kod beklemeyi yalnızca buradan yapar."""
    if seconds > 0:
        await _sleeper(seconds)


def set_sleeper(sleeper: Callable[[float], Awaitable[None]] | None) -> None:
    global _sleeper
    _sleeper = sleeper or asyncio.sleep


def set_timezone(name: str) -> None:
    global _tz
    _tz = ZoneInfo(name)


def timezone() -> ZoneInfo:
    return _tz


def to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def to_local(dt: datetime) -> datetime:
    return to_utc(dt).astimezone(_tz)


def local_now() -> datetime:
    return to_local(now())


def local_date(dt: datetime | None = None) -> date:
    return to_local(dt or now()).date()


def iso(dt: datetime | None = None) -> str:
    """Veritabanı biçimi: UTC, saniye duyarlığı, sıralanabilir metin."""
    return to_utc(dt or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return to_utc(datetime.fromisoformat(text.replace("Z", "+00:00")))
    except ValueError:
        return None


def day_start(d: date | datetime | None = None) -> datetime:
    """O yerel günün 00:00'ı, UTC olarak."""
    if d is None or isinstance(d, datetime):
        d = local_date(d)
    return datetime(d.year, d.month, d.day, tzinfo=_tz).astimezone(UTC)


def month_start(d: date | datetime | None = None) -> datetime:
    """O yerel ayın ilk günü 00:00, UTC olarak."""
    if d is None or isinstance(d, datetime):
        d = local_date(d)
    return datetime(d.year, d.month, 1, tzinfo=_tz).astimezone(UTC)


def week_key(d: date | datetime | None = None) -> str:
    """ISO hafta anahtarı, örnek 2026-W41. datetime verilirse yerel tarihe çevrilir."""
    if d is None or isinstance(d, datetime):
        d = local_date(d)
    year, week, _ = d.isocalendar()
    return f"{year}-W{week:02d}"


def week_start(d: date | datetime | None = None) -> datetime:
    """O haftanın pazartesi 00:00'ı (yerel), UTC olarak."""
    if d is None or isinstance(d, datetime):
        d = local_date(d)
    monday = d - timedelta(days=d.weekday())
    return datetime(monday.year, monday.month, monday.day, tzinfo=_tz).astimezone(UTC)


def format_date_tr(d: date | datetime, *, weekday: bool = True) -> str:
    """5 Ekim Pazartesi. Sistem yereline güvenilmez."""
    if isinstance(d, datetime):
        d = local_date(d)
    text = f"{d.day} {MONTHS_TR[d.month - 1]}"
    return f"{text} {WEEKDAYS_TR[d.weekday()]}" if weekday else text


def format_duration(seconds: float) -> str:
    """dd:ss, bir saati geçerse s:dd:ss."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def parse_hhmm(text: str) -> tuple[int, int] | None:
    """"08:30" → (8, 30). Geçersizse None."""
    parts = text.strip().split(":")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        return None
    hour, minute = int(parts[0]), int(parts[1])
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return hour, minute
    return None


def last_weekly_slot(day: str, hhmm: str, moment: datetime | None = None) -> datetime:
    """Haftalık işin şu ana kadarki son vadesi: verilen gün ve saatin geçmişteki en yakın anı (UTC)."""
    local = to_local(moment or now())
    hour, minute = parse_hhmm(hhmm) or (10, 0)
    target = WEEKDAY_KEYS.index(day)
    slot = (local - timedelta(days=(local.weekday() - target) % 7)).replace(hour=hour, minute=minute,
                                                                            second=0, microsecond=0)
    if slot > local:
        slot -= timedelta(days=7)
    return slot.astimezone(UTC)
