"""Çekicilerin ortak tipleri."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from haberajansi.config import Settings
from haberajansi.db.repo_sources import Source
from haberajansi.sources.http import HttpClient


@dataclass
class RawItem:
    """Bir kaynaktan gelen tek kayıt, veritabanına yazılmadan önceki hali."""
    external_id: str
    kind: str                         # article|post|video|release|paper|digest
    url: str
    title: str
    author: str | None = None
    published_at: datetime | None = None
    snippet: str | None = None
    content_html: str | None = None   # akış tam metin verdiyse
    content_text: str | None = None   # çekici metni kendisi ayıkladıysa (site haritası)
    discussion_url: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    backfill: bool = False            # çekici "geçmiş" olduğunu biliyorsa (site haritası ilk çalıştırma)


@dataclass
class FetchResult:
    items: list[RawItem] = field(default_factory=list)
    not_modified: bool = False
    etag: str | None = None
    last_modified: str | None = None


@dataclass
class FetchContext:
    http: HttpClient
    settings: Settings
    window_start: datetime
    window_end: datetime
    # Kaynağın kayıtlı external_id kümesi. Site haritası çekicisi bilinen sayfayı yeniden çekmez.
    known_ids: Callable[[Source], set[str]] = lambda source: set()
    # Takip edilen kaynakların site anahtarları (Hacker News ön eleği için).
    followed_sites: frozenset[str] = frozenset()


class FetchError(Exception):
    """Kaynak çekilemedi ya da yanıtı ayrıştırılamadı. İleti kısa ve Türkçedir."""


class Fetcher(Protocol):
    async def fetch(self, source: Source, ctx: FetchContext) -> FetchResult: ...
