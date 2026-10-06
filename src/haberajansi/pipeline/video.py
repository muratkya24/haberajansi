"""Video: altyazı çekme, video özeti ve "Günün videosu" (docs/01 Ö11)."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from haberajansi import log, timeutil
from haberajansi.db import repo_items, repo_misc
from haberajansi.pipeline.run import RunContext

logger = log.get("video")

LANGUAGES = ("tr", "en")            # önce Türkçe, sonra İngilizce
CHUNK_SECONDS = 30
REQUEST_EVENT = "transcript_request"


@dataclass(frozen=True)
class Snippet:
    start: float                    # saniye
    text: str


@dataclass(frozen=True)
class Transcript:
    language: str
    snippets: list[Snippet]


class TranscriptMissing(Exception):
    """Videonun altyazısı yok ya da kapalı."""


class TranscriptBlocked(Exception):
    """YouTube isteği engelledi."""


Fetcher = Callable[[str, Sequence[str]], Transcript]


def youtube_fetcher(video_id: str, languages: Sequence[str]) -> Transcript:
    """youtube-transcript-api ile çeker (eşzamanlı). Kütüphanenin hataları kendi sınıflarımıza çevrilir."""
    from youtube_transcript_api import (IpBlocked, NoTranscriptFound, RequestBlocked, TranscriptsDisabled,
                                        YouTubeTranscriptApi)

    try:
        fetched = YouTubeTranscriptApi().fetch(video_id, languages=tuple(languages))
    except (RequestBlocked, IpBlocked) as exc:
        raise TranscriptBlocked(type(exc).__name__) from None
    except (NoTranscriptFound, TranscriptsDisabled) as exc:
        raise TranscriptMissing(type(exc).__name__) from None
    return Transcript(fetched.language_code, [Snippet(float(s.start), s.text) for s in fetched.snippets])


_fetcher: Fetcher = youtube_fetcher


def set_fetcher(fetcher: Fetcher | None) -> None:
    """Testler çekiciyi değiştirir; None gerçek çekiciye döner."""
    global _fetcher
    _fetcher = fetcher or youtube_fetcher


def chunk(snippets: Sequence[Snippet], seconds: int = CHUNK_SECONDS) -> list[tuple[int, str]]:
    """Altyazı parçalarını yaklaşık `seconds` saniyelik satırlara toplar: (başlangıç saniyesi, metin)."""
    lines: list[tuple[int, list[str]]] = []
    for snippet in sorted(snippets, key=lambda s: s.start):
        text = " ".join(snippet.text.split())
        if not text:
            continue
        if not lines or snippet.start - lines[-1][0] >= seconds:
            lines.append((int(snippet.start), []))
        lines[-1][1].append(text)
    return [(start, " ".join(parts)) for start, parts in lines]


def format_lines(lines: Sequence[tuple[int, str]], max_chars: int) -> str:
    """Döküm biçimi: satır başına "[sn=1100] metin". Sınır satır ortasından kesmez."""
    out: list[str] = []
    used = 0
    for start, text in lines:
        line = f"[sn={start}] {text}"
        if used + len(line) + 1 > max_chars:
            break
        out.append(line)
        used += len(line) + 1
    return "\n".join(out)


def stamps_of(transcript: str | None) -> list[int]:
    """Dökümdeki zaman damgaları, sırayla."""
    stamps = []
    for line in (transcript or "").splitlines():
        if line.startswith("[sn="):
            head = line[4:line.find("]")]
            if head.isdigit():
                stamps.append(int(head))
    return stamps


def keep_start(snippets: Sequence[Snippet], *, long_minutes: int, keep_minutes: int) -> tuple[list[Snippet], bool]:
    """Uzun video kuralı: long_minutes'tan uzun videonun yalnızca ilk keep_minutes dakikası kalır."""
    duration = max((s.start for s in snippets), default=0.0)
    if duration <= long_minutes * 60:
        return list(snippets), False
    return [s for s in snippets if s.start < keep_minutes * 60], True


def requests_today(conn: sqlite3.Connection) -> int:
    since = timeutil.iso(timeutil.day_start())
    return int(conn.execute("SELECT COUNT(*) FROM events WHERE type=? AND at >= ?", (REQUEST_EVENT, since)).fetchone()[0])


def note_of(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM video_notes WHERE item_id=?", (item_id,)).fetchone()


def _save_note(conn: sqlite3.Connection, item_id: int, status: str, language: str | None, transcript: str | None) -> None:
    conn.execute(
        "INSERT INTO video_notes(item_id, transcript_status, transcript_lang, transcript, updated_at) "
        "VALUES(?, ?, ?, ?, ?) ON CONFLICT(item_id) DO UPDATE SET transcript_status=excluded.transcript_status, "
        "transcript_lang=excluded.transcript_lang, transcript=excluded.transcript, updated_at=excluded.updated_at",
        (item_id, status, language, transcript, timeutil.iso()))


async def load_transcript(ctx: RunContext, item: sqlite3.Row) -> sqlite3.Row | None:
    """Videonun altyazısını çeker ve video_notes içine yazar; kaydı döndürür.

    Denenmiş video yeniden istenmez. Günlük istek sınırı dolduysa ya da video kimliği yoksa None döner
    (özet o zaman video açıklamasından yazılır). Hiçbir hata hattı durdurmaz.
    """
    conn, enrich = ctx.conn, ctx.cfg.settings.enrich
    existing = note_of(conn, item["id"])
    if existing is not None:
        return existing
    video_id = repo_items.extra_of(item).get("video_id")
    if not video_id or requests_today(conn) >= enrich.video_transcripts_per_day:
        return None
    repo_misc.add_event(conn, REQUEST_EVENT, ref_type="item", ref_id=item["id"])
    try:
        fetched = await asyncio.to_thread(_fetcher, video_id, LANGUAGES)
    except TranscriptBlocked as exc:
        logger.warning("altyazı isteği engellendi (%s): %s", video_id, exc)
        _save_note(conn, item["id"], "blocked", None, None)
    except TranscriptMissing:
        _save_note(conn, item["id"], "none", None, None)
    except Exception as exc:
        logger.warning("altyazı alınamadı (%s): %s", video_id, type(exc).__name__)
        _save_note(conn, item["id"], "error", None, None)
    else:
        kept, shortened = keep_start(fetched.snippets, long_minutes=enrich.video_long_minutes,
                                     keep_minutes=enrich.video_long_keep_minutes)
        text = format_lines(chunk(kept), enrich.video_max_chars)
        extra = repo_items.extra_of(item)
        # Akışta süre yok; son zaman damgasından hesaplanır.
        extra["duration_s"] = int(max((s.start for s in fetched.snippets), default=0))
        extra["transcript_minutes"] = enrich.video_long_keep_minutes if shortened else None
        repo_items.set_extra(conn, item["id"], extra)
        _save_note(conn, item["id"], "ok" if text else "none", fetched.language if text else None, text or None)
    return note_of(conn, item["id"])
