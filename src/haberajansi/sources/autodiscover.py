"""Akış bulma ve adres çözümleme (docs/03 bölüm 3.2, adım 11.2).

Bir adresi takip edilebilir kaynağa çevirir: site için akış aranır, YouTube videosundan kanala gidilir,
Reddit topluluğu ve GitHub deposu kendi kaynak türlerine çevrilir.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import timedelta
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qsl, urljoin, urlsplit

from haberajansi import log, timeutil
from haberajansi.config import Config
from haberajansi.db import repo_discovery
from haberajansi.sources import mentions, youtube
from haberajansi.sources.base import FetchError
from haberajansi.sources.http import HttpClient, HttpError
from haberajansi.sources.rss import parse_feed_bytes
from haberajansi.text import htmlutil, urls

logger = log.get("discovery")

FEED_TYPES = ("application/rss+xml", "application/atom+xml")
COMMON_PATHS = ("/feed", "/rss.xml", "/atom.xml", "/index.xml", "/feed.xml")
MAX_LINK_TAGS = 3
OEMBED_URL = "https://www.youtube.com/oembed"
CHANNEL_URL = "https://www.youtube.com/channel/{id}"
_CHANNEL_ID = r"UC[A-Za-z0-9_-]{22}"
_CHANNEL_PATH = re.compile(rf"^/channel/({_CHANNEL_ID})")
_CHANNEL_IN_PAGE = (re.compile(rf'<link rel="canonical" href="https://www\.youtube\.com/channel/({_CHANNEL_ID})"'),
                    re.compile(rf'<meta itemprop="identifier" content="({_CHANNEL_ID})"'),
                    re.compile(rf'"externalId":"({_CHANNEL_ID})"'))
_REDDIT_PATH = re.compile(r"^/r/([A-Za-z0-9_]{2,21})(?:/|$)")
_GITHUB_PATH = re.compile(r"^/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?(?:/|$)")


class NoFeed(Exception):
    """Adres takip edilebilir bir kaynağa çevrilemedi (`no_feed`). İleti kısa ve Türkçedir."""


@dataclass(frozen=True)
class Resolved:
    """Çözülen kaynak: `sources` tablosuna yazılacak alanlar."""
    kind: str                         # rss|youtube|reddit
    category: str                     # blog|youtube|topluluk|arac
    url: str                          # akış ya da topluluk adresi
    name: str
    site_key: str                     # aynı kaynağın ikinci kez eklenmesini önlemek için
    home_url: str
    options: dict[str, Any] = field(default_factory=dict)


class _LinkTags(HTMLParser):
    """<link rel="alternate" type="application/rss+xml|atom+xml" href="..."> etiketleri."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "link":
            return
        values = {name: (value or "").strip() for name, value in attrs}
        if ("alternate" in values.get("rel", "").lower().split() and values.get("type", "").lower() in FEED_TYPES
                and values.get("href")):
            self.hrefs.append(values["href"])


def feed_links(markup: str, base_url: str) -> list[str]:
    """Sayfadaki akış bağlantıları, tam adres olarak. Yorum akışları sona alınır."""
    parser = _LinkTags()
    try:
        parser.feed(markup)
    except Exception:  # bozuk HTML: o ana kadar bulunanlar kullanılır
        pass
    links = list(dict.fromkeys(urljoin(base_url, href) for href in parser.hrefs))
    return sorted(links, key=lambda link: "comment" in link.lower())


def _feed_title(data: bytes) -> str | None:
    """Gövde akış olarak ayrışıyorsa akışın başlığı (yoksa boş metin); ayrışmıyorsa None."""
    try:
        parsed = parse_feed_bytes(data)
    except FetchError:
        return None
    if not parsed.entries and not parsed.version:
        return None
    return htmlutil.clean_title(parsed.feed.get("title")) or ""


async def _try_feed(http: HttpClient, url: str) -> tuple[str, str] | None:
    try:
        response = await http.get(url)
    except HttpError:
        return None
    title = _feed_title(response.content)
    return (response.url, title) if title is not None else None


async def find_feed(http: HttpClient, home_url: str, *, page: str | None = None) -> tuple[str, str]:
    """Sitenin akışı: (akış adresi, akış başlığı). Bulunamazsa NoFeed.

    Önce ana sayfadaki <link rel="alternate"> etiketleri, sonra yaygın yollar denenir. Bulunan adres
    ayrıştırılarak doğrulanır.
    """
    base = home_url
    if page is None:
        try:
            response = await http.get(home_url)
            page, base = response.text, response.url
        except HttpError:
            page = ""                                    # ana sayfa açılmadı; yaygın yollar yine denenir
    candidates = feed_links(page, base)[:MAX_LINK_TAGS]
    parts = urlsplit(base)
    origin = f"{parts.scheme}://{parts.netloc}"
    roots = [origin] if parts.path.strip("/") == "" else [base.rstrip("/"), origin]
    candidates += [root + path for root in roots for path in COMMON_PATHS]
    for url in dict.fromkeys(candidates):
        found = await _try_feed(http, url)
        if found:
            return found
    raise NoFeed("akış bulunamadı")


# --- YouTube ---

def youtube_channel_id(url: str) -> str | None:
    """Adres kanal kimliğini taşıyorsa (kanal sayfası ya da kanal akışı) kimlik."""
    parts = urlsplit(url)
    match = _CHANNEL_PATH.match(parts.path)
    if match:
        return match.group(1)
    channel = dict(parse_qsl(parts.query)).get("channel_id", "")
    return channel if re.fullmatch(_CHANNEL_ID, channel) else None


def _transient(exc: HttpError) -> bool:
    return exc.status is None or exc.status >= 500


async def _channel_from_page(http: HttpClient, url: str) -> str:
    try:
        text = (await http.get(url)).text
    except HttpError as exc:
        if _transient(exc):
            raise
        raise NoFeed(f"kanal sayfası açılamadı ({exc.reason})") from exc
    for pattern in _CHANNEL_IN_PAGE:
        match = pattern.search(text)
        if match:
            return match.group(1)
    raise NoFeed("kanal kimliği bulunamadı")


async def youtube_channel(http: HttpClient, url: str, *, pages: dict[str, str] | None = None) -> tuple[str, str | None]:
    """Video ya da kanal adresinden (kanal kimliği, kanal adı). Ad bilinmiyorsa None.

    Video için oEmbed yanıtındaki kanal adresine, oradan kanal kimliğine gidilir. `pages` aynı kanalın
    sayfasını bir çalıştırmada bir kez çekmek içindir (sayfa büyük). Geçici ağ hatası HttpError olarak kalır.
    """
    direct = youtube_channel_id(url)
    if direct:
        return direct, None
    name = None
    if urls.youtube_video_id(url):
        try:
            data = (await http.get(OEMBED_URL, params={"url": urls.canonical_url(url), "format": "json"})).json()
        except HttpError as exc:
            if _transient(exc):
                raise
            raise NoFeed(f"video bilgisi alınamadı ({exc.reason})") from exc
        except ValueError as exc:
            raise NoFeed("video bilgisi okunamadı") from exc
        url, name = str(data.get("author_url") or ""), (str(data.get("author_name") or "").strip() or None)
        if not urls.is_youtube(url):
            raise NoFeed("videonun kanalı bulunamadı")
    pages = pages if pages is not None else {}
    if url not in pages:
        pages[url] = youtube_channel_id(url) or await _channel_from_page(http, url)
    return pages[url], name


async def _resolve_youtube(http: HttpClient, url: str) -> Resolved:
    channel_id, name = await youtube_channel(http, url)
    feed = await _try_feed(http, youtube.feed_url(channel_id))
    if feed is None:
        raise NoFeed("kanalın akışı açılamadı")
    return Resolved(kind="youtube", category="youtube", url=youtube.feed_url(channel_id),
                    name=name or feed[1] or channel_id, site_key=mentions.youtube_key(channel_id),
                    home_url=CHANNEL_URL.format(id=channel_id), options={"channel_id": channel_id})


# --- Reddit ve GitHub ---

def reddit_community(url: str) -> Resolved | None:
    match = _REDDIT_PATH.match(urlsplit(url).path)
    if not urls.is_reddit(url) or not match:
        return None
    name = match.group(1)
    home = f"https://www.reddit.com/r/{name}/"
    return Resolved(kind="reddit", category="topluluk", url=home, name=f"r/{name}",
                    site_key=f"reddit.com/r/{name.lower()}", home_url=home, options={"subreddit": name})


def github_releases(url: str) -> Resolved | None:
    """Depo adresi sürüm akışına çevrilir (docs/01 Ö14)."""
    match = _GITHUB_PATH.match(urlsplit(url).path)
    if urls.host_of(url) != "github.com" or not match:
        return None
    repo = f"{match.group(1)}/{match.group(2)}"
    home = f"https://github.com/{repo}"
    return Resolved(kind="rss", category="arac", url=f"{home}/releases.atom", name=f"{match.group(2)} sürümleri",
                    site_key=f"github.com/{repo.lower()}", home_url=home, options={"release": True, "repo": repo})


# --- genel ---

def normalize(text: str) -> str:
    """Kullanıcının yazdığı adres: şema yoksa https eklenir."""
    text = text.strip()
    if text and "://" not in text:
        text = "https://" + text
    return text


async def _get_home(http: HttpClient, url: str):
    """Sayfayı çeker. Site anahtarında www. atıldığı için yalın alan adı açılmazsa www. ile bir kez daha denenir."""
    try:
        return await http.get(url)
    except HttpError as exc:
        parts = urlsplit(url)
        if exc.status is not None or parts.netloc.startswith("www."):
            raise
        return await http.get(f"{parts.scheme}://www.{parts.netloc}{parts.path or '/'}")


async def resolve(http: HttpClient, address: str) -> Resolved:
    """Adresi kaynağa çevirir: site, akış, YouTube, Reddit ya da GitHub. Çevrilemezse NoFeed."""
    url = normalize(address)
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or "." not in parts.netloc:
        raise NoFeed("adres geçerli değil")
    if urls.is_youtube(url):
        return await _resolve_youtube(http, url)
    community = reddit_community(url)
    if community:
        return community
    if urls.is_reddit(url):
        raise NoFeed("Reddit için topluluk adresi gerekli (reddit.com/r/ad)")
    if urls.host_of(url) == "github.com":
        repo = github_releases(url)
        if repo is None or await _try_feed(http, repo.url) is None:
            raise NoFeed("GitHub için depo adresi gerekli (github.com/sahip/depo)")
        return repo
    try:
        response = await _get_home(http, url)
    except HttpError as exc:
        # Sayfa açılmadıysa yaygın yollar yine denenir (bot korumalı ana sayfa, açık akış).
        feed_url, title = await find_feed(http, url, page="")
        logger.info("ana sayfa açılamadı (%s), akış yaygın yoldan bulundu: %s", exc.reason, feed_url)
    else:
        parts = urlsplit(response.url)                    # yönlendirme ya da www. sonrası gerçek adres
        title = _feed_title(response.content)
        if title is not None:
            feed_url = response.url                       # adresin kendisi akış
        else:
            feed_url, title = await find_feed(http, response.url, page=response.text)
    site = urls.site_key(url)
    home = f"https://{site}" if urls.host_of(url) in urls.SHARED_HOSTS else f"{parts.scheme}://{parts.netloc}"
    return Resolved(kind="rss", category="blog", url=feed_url, name=title or site, site_key=site, home_url=home)


async def resolve_pending_youtube(conn: sqlite3.Connection, cfg: Config, http: HttpClient) -> int:
    """Bekleyen YouTube anmalarının anahtarını `yt:<kanal kimliği>` yapar. Çözülen anma sayısını döndürür.

    Kanal adı aday kaydına yazılır. Videosu kaldırılmış anmalar bir daha denenmez.
    """
    settings = cfg.settings.discovery
    since = timeutil.iso(timeutil.now() - timedelta(days=settings.window_days))
    rows = repo_discovery.pending_youtube(conn, mentions.YOUTUBE_PENDING_KEY, since, settings.youtube_resolve_max)
    by_video: dict[str, tuple[str, str | None] | None] = {}
    pages: dict[str, str] = {}
    resolved = 0
    for row in rows:
        url = row["url"]
        if url not in by_video:
            try:
                by_video[url] = await youtube_channel(http, url, pages=pages)
            except NoFeed as exc:
                logger.info("video kanalı çözülemedi: %s", exc)
                by_video[url] = None
            except Exception:
                logger.exception("video kanalı çözülürken beklenmeyen hata")
                continue                                  # geçici olabilir; sonraki raporda yeniden denenir
        channel = by_video.get(url)
        if channel is None:
            repo_discovery.set_mention_site(conn, row["id"], mentions.YOUTUBE_UNKNOWN_KEY)
            continue
        channel_id, name = channel
        repo_discovery.set_mention_site(conn, row["id"], mentions.youtube_key(channel_id))
        fields = {"home_url": CHANNEL_URL.format(id=channel_id), "feed_url": youtube.feed_url(channel_id)}
        if name:
            fields["name"] = name
        repo_discovery.upsert_candidate(conn, mentions.youtube_key(channel_id), "youtube", **fields)
        resolved += 1
    return resolved
