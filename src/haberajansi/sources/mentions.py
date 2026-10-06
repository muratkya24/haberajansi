"""Bağlantı anmalarının kaydı (docs/01 Ö10, kanıt toplama).

Topluluk ve bülten kaynaklarının bağladığı dış siteler kaydedilir. Keşif birkaç haftalık
birikmiş veri istediği için kayıt ilk çekimden itibaren tutulur.
"""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Sequence
from urllib.parse import urlsplit

from haberajansi.config import Config
from haberajansi.db import repo_discovery, repo_items, repo_sources
from haberajansi.text import urls

STRONG, WEAK = 1.0, 0.5
HN_STRONG_POINTS = 100
REDDIT_STRONG_RANK = 10
# Kanal kimliği video adresinden çıkmaz; adım 11.2'de çözülene kadar geçici anahtar.
YOUTUBE_PENDING_KEY = "yt:pending"
# Kanalı çözülemeyen (silinmiş, gizli) videoların anahtarı; aday olmaz.
YOUTUBE_UNKNOWN_KEY = "yt:unknown"
# Bülten içeriğindeki görsel ve medya bağlantıları (substackcdn.com gibi) site anması değildir.
MEDIA_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".mp4", ".mov", ".mp3", ".wav")
_MEDIA_HOST_LABEL = re.compile(r"^(?:cdn|static|img|images|media|assets)\d*$|cdn$")


def youtube_key(channel_id: str) -> str:
    """YouTube kanalının site anahtarı."""
    return f"yt:{channel_id}"


def is_media_link(url: str) -> bool:
    """Görsel dosyası ya da içerik dağıtım sunucusu (cdn.x.com, static01.x.com, substackcdn.com)."""
    if urlsplit(url).path.lower().endswith(MEDIA_SUFFIXES):
        return True
    labels = urls.host_of(url).split(".")
    return any(_MEDIA_HOST_LABEL.search(label) for label in labels[:-1])


def is_generic(url: str, generic_sites: Iterable[str]) -> bool:
    """Genel site mi? Alt alan adları da sayılır (en.wikipedia.org), ama ad.substack.com gibi
    alt alan adı ayrı bir site olan barındırıcılarda yalnızca ana alan adı geneldir."""
    host = urls.host_of(url)
    return any(host == site or (host.endswith("." + site) and site not in urls.SUBDOMAIN_SITE_HOSTS)
               for site in generic_sites)


def _record(conn: sqlite3.Connection, cfg: Config, followed: frozenset[str], *, url: str, title: str | None,
            own_urls: Sequence[str], via_source_id: int, signal: str, strength: float, item_id: int) -> bool:
    if not url.startswith(("http://", "https://")) or is_media_link(url):
        return False
    canonical = urls.canonical_url(url)
    if urls.is_youtube(url):
        if not urls.youtube_video_id(url):
            return False                                   # kanal ya da arama sayfası: video değil
        site_key, site_kind = YOUTUBE_PENDING_KEY, "youtube"
    else:
        site_key, site_kind = urls.site_key(url), "web"
        if not site_key or site_key in followed or is_generic(url, cfg.settings.discovery.generic_sites):
            return False
        if any(urls.same_site(url, own) for own in own_urls):
            return False                                   # maddenin kendi sitesi
    return repo_discovery.add_mention(conn, site_key=site_key, site_kind=site_kind, url=canonical, title=title,
                                      via_source_id=via_source_id, signal=signal, strength=strength,
                                      item_id=item_id)


def record_for_items(conn: sqlite3.Connection, cfg: Config, followed: frozenset[str],
                     item_ids: Sequence[int]) -> int:
    """Verilen maddelerin anmalarını yazar. Yeni eklenen anma sayısını döndürür."""
    added = 0
    sources = {s.id: s for s in repo_sources.list_sources(conn)}
    for row in repo_items.get_many(conn, item_ids):
        if row["is_backfill"]:
            continue                                       # geçmiş maddeler bugünün kanıtı sayılmaz
        source = sources[row["source_id"]]
        extra = repo_items.extra_of(row)
        if source.kind in ("hackernews", "reddit"):
            if not row["discussion_url"] or row["url"] == row["discussion_url"]:
                continue                                   # dış bağlantısı olmayan gönderi
            if source.kind == "hackernews":
                signal = "hn"
                strength = STRONG if (extra.get("hn_points") or 0) >= HN_STRONG_POINTS else WEAK
            else:
                signal = "reddit"
                strength = STRONG if (extra.get("reddit_rank") or 99) <= REDDIT_STRONG_RANK else WEAK
            added += _record(conn, cfg, followed, url=row["url"], title=row["title"],
                             own_urls=(row["discussion_url"],), via_source_id=source.id, signal=signal,
                             strength=strength, item_id=row["id"])
        elif source.category == "bulten":
            for url, text in extra.get("links") or []:
                added += _record(conn, cfg, followed, url=url, title=text or None,
                                 own_urls=(row["url"], source.url), via_source_id=source.id,
                                 signal="newsletter", strength=WEAK, item_id=row["id"])
    return added
