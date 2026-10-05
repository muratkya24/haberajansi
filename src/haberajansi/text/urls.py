"""Kanonik adres ve site anahtarı (docs/03 bölüm 3.1 ve 3.2)."""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

DROP_PARAMS = {"ref", "ref_src", "fbclid", "gclid", "mc_cid", "mc_eid", "source", "via", "s", "share"}
# Ortak barındırma siteleri: ana makine tek başına siteyi ayırt etmez, ilk yol parçası eklenir.
SHARED_HOSTS = {"medium.com", "github.com", "dev.to"}
# Alt alan adı ayrı bir site olan barındırıcılar (ad.substack.com gibi).
SUBDOMAIN_SITE_HOSTS = {"substack.com", "github.io", "bearblog.dev", "blogspot.com", "medium.com", "wordpress.com"}
YOUTUBE_HOSTS = {"youtube.com", "youtu.be", "youtube-nocookie.com", "music.youtube.com"}
REDDIT_HOSTS = ("reddit.com", "redd.it")

_YT_PATH = re.compile(r"^/(?:embed|live|shorts|v)/([A-Za-z0-9_-]{6,})")
_ARXIV_PATH = re.compile(r"^/(?:abs|pdf|html)/([^/?#]+?)(?:v\d+)?(?:\.pdf)?/?$")


def _host(netloc: str) -> str:
    host = netloc.lower().split("@")[-1]
    if host.endswith(":80") or host.endswith(":443"):
        host = host.rsplit(":", 1)[0]
    for prefix in ("www.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    return host


def host_of(url: str) -> str:
    """www. ve m. atılmış, küçük harfli ana makine. Geçersiz adreste boş metin."""
    try:
        return _host(urlsplit(url.strip()).netloc)
    except ValueError:
        return ""


def youtube_video_id(url: str) -> str | None:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    host = _host(parts.netloc)
    if host == "youtu.be":
        video_id = parts.path.strip("/").split("/")[0]
        return video_id or None
    if host in YOUTUBE_HOSTS:
        if parts.path == "/watch":
            return dict(parse_qsl(parts.query)).get("v") or None
        match = _YT_PATH.match(parts.path)
        if match:
            return match.group(1)
    return None


def is_youtube(url: str) -> bool:
    return host_of(url) in YOUTUBE_HOSTS


def is_reddit(url: str) -> bool:
    host = host_of(url)
    return any(host == h or host.endswith("." + h) for h in REDDIT_HOSTS)


def canonical_url(url: str) -> str:
    """İzleme parametreleri atılmış, karşılaştırılabilir adres."""
    url = url.strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if not parts.netloc:
        return url
    host = _host(parts.netloc)

    video_id = youtube_video_id(url)
    if video_id:
        return f"https://www.youtube.com/watch?v={video_id}"
    if host == "arxiv.org":
        match = _ARXIV_PATH.match(parts.path)
        if match:
            return f"https://arxiv.org/abs/{match.group(1)}"

    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if k.lower() not in DROP_PARAMS and not k.lower().startswith("utm_")]
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), host, path, urlencode(query), ""))


def site_key(url: str) -> str:
    """Keşif için site anahtarı: ana makine, ortak barındırmada ilk yol parçasıyla."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return ""
    host = _host(parts.netloc)
    if host in SHARED_HOSTS:
        first = parts.path.strip("/").split("/")[0]
        if first:
            return f"{host}/{first.lower()}"
    return host


def same_site(url_a: str, url_b: str) -> bool:
    key = site_key(url_a)
    return bool(key) and key == site_key(url_b)
