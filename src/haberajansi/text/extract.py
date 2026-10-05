"""trafilatura sarmalayıcısı: yazı metni, başlık ve bağlantıları koruyan ayıklama."""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field

import trafilatura

from haberajansi.text import htmlutil

_MD_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
_SITE_SUFFIX = re.compile(r"\s+[|\\–—]\s+[^|\\–—]{1,40}$")


@dataclass
class Extracted:
    title: str
    text: str
    status: str                                   # ok|partial|failed
    links: list[tuple[str, str]] = field(default_factory=list)
    truncated: bool = False


def _cut(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    cut = text[:max_chars]
    newline = cut.rfind("\n")
    return (cut[:newline] if newline > max_chars * 0.8 else cut).rstrip(), True


def markdown_links(markdown: str) -> list[tuple[str, str]]:
    """Markdown metnindeki (adres, metin) çiftleri, sırayla ve yinelenenler atılarak."""
    seen: set[str] = set()
    links = []
    for text, url in _MD_LINK.findall(markdown):
        if url not in seen:
            seen.add(url)
            links.append((url, htmlutil.one_line(text)))
    return links


def extract_with_links(html: str, url: str | None = None, *, max_chars: int = 40000) -> tuple[str, list[tuple[str, str]]]:
    """Bağlantıları [metin](adres) biçiminde koruyan metin ve bağlantı listesi. Bülten ayıklama içindir."""
    try:
        markdown = trafilatura.extract(html, url=url, include_links=True, output_format="markdown",
                                       include_comments=False) or ""
    except Exception:  # trafilatura bozuk HTML'de beklenmedik hata verebilir
        markdown = ""
    # Bağlantı listesi kesilmeden önceki metinden çıkar: modelin gördüğü her adres listede olmalı.
    return _cut(markdown, max_chars)[0], markdown_links(markdown)


def extract_article(html: str, url: str | None = None, *, partial_chars: int = 1200,
                    max_chars: int = 24000) -> Extracted:
    """Yazının başlığı, metni, durumu ve içindeki bağlantılar."""
    try:
        doc = trafilatura.bare_extraction(html, url=url, with_metadata=True, include_comments=False)
    except Exception:
        doc = None
    text = ((doc.text if doc else "") or "").strip()
    title = htmlutil.clean_title(doc.title if doc else "")
    if not title:
        title = _SITE_SUFFIX.sub("", htmlutil.html_title(html))
    if not text:
        return Extracted(title=title, text="", status="failed")
    text, truncated = _cut(text, max_chars)
    _, links = extract_with_links(html, url)
    status = "partial" if len(text) < partial_chars else "ok"
    return Extracted(title=title, text=text, status=status, links=links, truncated=truncated)


async def extract_article_async(html: str, url: str | None = None, **kwargs: int) -> Extracted:
    return await asyncio.to_thread(lambda: extract_article(html, url, **kwargs))


async def extract_with_links_async(html: str, url: str | None = None, **kwargs: int) -> tuple[str, list[tuple[str, str]]]:
    return await asyncio.to_thread(lambda: extract_with_links(html, url, **kwargs))


def reading_minutes(text: str | None) -> int:
    """Dakikada 200 kelime, en az 1 dakika."""
    return max(1, round(len((text or "").split()) / 200))
