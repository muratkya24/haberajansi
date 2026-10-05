"""HTML arındırma, bağlantı çıkarma ve metin kısaltma."""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

_BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6",
               "blockquote", "pre", "section", "article", "hr"}
_SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}
_WS = re.compile(r"\s+")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)


class _TextExtractor(HTMLParser):
    def __init__(self, base_url: str | None) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._base = base_url
        self._skip = 0
        self._href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "a":
            href = dict(attrs).get("href")
            self._href, self._link_text = (href.strip() if href else None), []

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "a" and self._href:
            url = urljoin(self._base, self._href) if self._base else self._href
            if url.startswith(("http://", "https://")):
                self.links.append((url, _WS.sub(" ", "".join(self._link_text)).strip()))
            self._href = None

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        self.parts.append(data)
        if self._href is not None:
            self._link_text.append(data)


def _parse(markup: str, base_url: str | None = None) -> _TextExtractor:
    parser = _TextExtractor(base_url)
    try:
        parser.feed(markup)
        parser.close()
    except Exception:  # bozuk HTML: o ana kadar toplanan metin kullanılır
        pass
    return parser


def strip_html(markup: str | None) -> str:
    """HTML'den düz metin. Paragraflar tek satır sonuyla ayrılır."""
    if not markup:
        return ""
    text = "".join(_parse(markup).parts)
    lines = [_WS.sub(" ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def extract_links(markup: str | None, base_url: str | None = None) -> list[tuple[str, str]]:
    """(adres, bağlantı metni) çiftleri, belge sırasıyla ve yinelenenler atılarak."""
    if not markup:
        return []
    seen: set[str] = set()
    result = []
    for url, text in _parse(markup, base_url).links:
        if url not in seen:
            seen.add(url)
            result.append((url, text))
    return result


def clean_title(text: str | None) -> str:
    """HTML varlıkları çözülür, etiketler atılır, boşluklar teke iner."""
    if not text:
        return ""
    text = html.unescape(text)
    if "<" in text and ">" in text:
        text = "".join(_parse(text).parts)
    return _WS.sub(" ", text).strip()


def truncate(text: str | None, limit: int) -> str:
    """En çok limit karakter. Kesilirse sözcük sınırında biter ve … ile işaretlenir."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    space = cut.rfind(" ")
    if space > limit * 0.6:
        cut = cut[:space]
    return cut.rstrip(" ,;:.-") + "…"


def one_line(text: str | None) -> str:
    return _WS.sub(" ", text or "").strip()


def html_title(markup: str) -> str:
    """<title> etiketinin içeriği, yoksa boş metin."""
    match = _TITLE.search(markup[:200_000])
    return clean_title(match.group(1)) if match else ""
