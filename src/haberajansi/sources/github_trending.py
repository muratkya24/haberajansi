"""GitHub Trending haftalık listesi (docs/03 bölüm 2.7). Resmî API yok, sayfa ayrıştırılır."""
from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass
from typing import Any

from haberajansi.db.repo_sources import Source
from haberajansi.sources.base import FetchError
from haberajansi.sources.http import HttpClient
from haberajansi.text import htmlutil

REPO_URL = "https://github.com/{name}"
_ARTICLE = re.compile(r'<article class="Box-row">(.*?)</article>', re.S)
_NAME = re.compile(r'<h2[^>]*>\s*<a[^>]*href="/([^"/]+/[^"/]+)"', re.S)
_DESCRIPTION = re.compile(r"<p(?:\s[^>]*)?>(.*?)</p>", re.S)      # <path> gibi etiketlere uymamalı
_LANGUAGE = re.compile(r'itemprop="programmingLanguage">([^<]+)<')
_STARS = re.compile(r'href="/[^"]+/stargazers"[^>]*>(.*?)</a>', re.S)
_WEEKLY = re.compile(r"([\d,.]+)\s+stars? this week")


@dataclass(frozen=True)
class Repo:
    name: str                     # sahip/depo
    description: str
    language: str | None
    stars: int | None             # toplam yıldız
    stars_week: int               # bu haftaki yıldız

    @property
    def url(self) -> str:
        return REPO_URL.format(name=self.name)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _number(text: str | None) -> int | None:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else None


def parse(page: str) -> list[Repo]:
    """Sayfadaki depolar, sayfa sırasıyla. Hiç depo ayrıştırılamazsa FetchError (sayfa yapısı değişmiş)."""
    repos = []
    for block in _ARTICLE.findall(page):
        name, weekly = _NAME.search(block), _WEEKLY.search(block)
        if not name or not weekly:
            continue
        description = _DESCRIPTION.search(block)
        language = _LANGUAGE.search(block)
        stars = _STARS.search(block)
        repos.append(Repo(
            name=html.unescape(name.group(1)),
            description=htmlutil.one_line(htmlutil.strip_html(description.group(1))) if description else "",
            language=html.unescape(language.group(1)).strip() if language else None,
            stars=_number(htmlutil.strip_html(stars.group(1))) if stars else None,
            stars_week=_number(weekly.group(1)) or 0))
    if not repos:
        raise FetchError("yükselen depolar sayfası ayrıştırılamadı")
    return repos


def page_urls(source: Source) -> list[str]:
    """Genel liste ve ayarlanan dillerin listeleri."""
    since = source.options.get("since", "weekly")
    base = source.url.rstrip("/")
    return [f"{base}/{language}?since={since}" if language else f"{base}?since={since}"
            for language in source.options.get("languages", [""])]


async def fetch(http: HttpClient, source: Source) -> list[Repo]:
    """Bütün sayfalardaki depolar; aynı depo bir kez. Bir sayfa düşerse diğerleri kullanılır."""
    repos: dict[str, Repo] = {}
    error: Exception | None = None
    for url in page_urls(source):
        try:
            for repo in parse((await http.get(url)).text):
                repos.setdefault(repo.name, repo)
        except Exception as exc:
            error = exc
    if not repos:
        raise error or FetchError("yükselen depolar alınamadı")
    return list(repos.values())
