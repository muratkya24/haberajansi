"""Kaynak keşfi: aday hesaplama (docs/01 Ö10).

Topluluk ve bülten kaynaklarının andığı siteler `link_mentions` tablosunda birikir. Burada son haftaların
anmalarından aday siteler çıkarılır. Hiçbir kaynak kullanıcı onayı olmadan eklenmez.
"""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from haberajansi import timeutil
from haberajansi.config import Config
from haberajansi.db import repo_discovery, repo_sources
from haberajansi.sources import mentions
from haberajansi.sources.orchestrate import followed_site_keys

YOUTUBE_PREFIX = "yt:"
# Kanalı çözülemeyen (silinmiş, gizli) videoların anahtarı; aday olmaz.
YOUTUBE_UNKNOWN_KEY = "yt:unknown"
MAX_WEEKS = 4


@dataclass(frozen=True)
class Found:
    """Koşulu sağlayan site ve kanıtı."""
    site_key: str
    site_kind: str                # web|youtube
    score: float                  # sinyal ağırlıklarının toplamı
    evidence: dict[str, Any]      # days, weeks, mentions, hn{count, points}, reddit[[ad, sayı]], newsletter, example


@dataclass(frozen=True)
class Result:
    collecting: bool              # veri birikiyor: ilk anmadan bu yana yeterli gün geçmedi
    data_days: int                # ilk anmadan bu yana geçen gün
    candidates: list[Found] = field(default_factory=list)


def youtube_key(channel_id: str) -> str:
    return f"{YOUTUBE_PREFIX}{channel_id}"


def followed_keys(conn: sqlite3.Connection, cfg: Config) -> set[str]:
    """Kayıtlı bütün kaynakların site ve kanal anahtarları. Duraklatılan ve çıkarılan kaynak da yeniden önerilmez."""
    sources = repo_sources.list_sources(conn)
    keys = set(followed_site_keys(sources, cfg.settings.discovery.generic_sites))
    for source in sources:
        if source.kind == "youtube":
            channel = source.options.get("channel_id") or source.url.partition("channel_id=")[2]
            if channel:
                keys.add(youtube_key(channel))
    return keys


def data_days(conn: sqlite3.Connection) -> int:
    """İlk anmadan bu yana geçen gün sayısı; hiç anma yoksa 0."""
    first = timeutil.parse_iso(repo_discovery.first_mention_at(conn))
    return (timeutil.local_date() - timeutil.local_date(first)).days if first else 0


def _evidence(rows: list[sqlite3.Row]) -> dict[str, Any]:
    days = {timeutil.local_date(timeutil.parse_iso(r["seen_at"])) for r in rows}
    span = (timeutil.local_date() - min(days)).days + 1
    hn = [r for r in rows if r["signal"] == "hn"]
    reddit: dict[str, int] = {}
    for row in rows:
        if row["signal"] == "reddit":
            reddit[row["via_name"]] = reddit.get(row["via_name"], 0) + 1
    points = sum(int(json.loads(r["item_extra"] or "{}").get("hn_points") or 0) for r in hn)
    # Örnek: en güçlü anmalardan en yenisi, başlığı olan.
    titled = [r for r in rows if r["title"]] or rows
    best = max(titled, key=lambda r: (r["strength"], r["seen_at"], r["id"]))
    return {
        "days": len(days), "weeks": min(MAX_WEEKS, max(1, math.ceil(span / 7))), "mentions": len(rows),
        "hn": {"count": len(hn), "points": points},
        "reddit": sorted(([name, count] for name, count in reddit.items()), key=lambda pair: (-pair[1], pair[0])),
        "newsletter": sum(1 for r in rows if r["signal"] == "newsletter"),
        "example": {"title": best["title"], "url": best["url"]},
    }


def compute(conn: sqlite3.Connection, cfg: Config) -> Result:
    """Son `window_days` günün anmalarından en çok `max_suggestions` aday (docs/01 Ö10, aday olma koşulu)."""
    settings = cfg.settings.discovery
    age = data_days(conn)
    if repo_discovery.first_mention_at(conn) is None or age < settings.min_data_days:
        return Result(collecting=True, data_days=age)
    since = timeutil.iso(timeutil.now() - timedelta(days=settings.window_days))
    by_site: dict[str, list[sqlite3.Row]] = {}
    for row in repo_discovery.mentions_since(conn, since):
        by_site.setdefault(row["site_key"], []).append(row)
    skip = followed_keys(conn, cfg) | repo_discovery.blocked_keys(conn) | {mentions.YOUTUBE_PENDING_KEY,
                                                                          YOUTUBE_UNKNOWN_KEY}
    found = []
    for site_key, rows in by_site.items():
        if site_key in skip:
            continue
        kind = rows[0]["site_kind"]
        if kind == "web" and mentions.is_generic(f"https://{site_key}", settings.generic_sites):
            continue
        evidence = _evidence(rows)
        if evidence["days"] < settings.min_distinct_days:
            continue
        found.append(Found(site_key, kind, round(sum(r["strength"] for r in rows), 2), evidence))
    found.sort(key=lambda f: (-f.score, -f.evidence["days"], f.site_key))
    return Result(collecting=False, data_days=age, candidates=found[:settings.max_suggestions])
