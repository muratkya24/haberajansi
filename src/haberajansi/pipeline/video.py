"""Video: altyazı çekme, video özeti ve "Günün videosu" (docs/01 Ö11)."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from haberajansi import log, timeutil
from haberajansi.bot.render import VideoView
from haberajansi.db import repo_bulletins, repo_items, repo_misc, repo_stories
from haberajansi.llm import registry
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.personalization import profile
from haberajansi.pipeline.run import RunContext

logger = log.get("video")

LANGUAGES = ("tr", "en")            # önce Türkçe, sonra İngilizce
CHUNK_SECONDS = 30
REQUEST_EVENT = "transcript_request"
SECTION = "video"
MAX_ATTEMPTS = 2                    # model "izlemeye değmez" derse sıradaki en iyi video bir kez denenir
NOT_WORTH = "hayir"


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


# --- Video özeti ve günün videosu (docs/04 bölüm 8.8, docs/05 bölüm 3.5) ---

def snap(seconds: int, stamps: Sequence[int]) -> int:
    """Modelin döndürdüğü saniye dökümde yoksa en yakın zaman damgasına çekilir."""
    return min(stamps, key=lambda stamp: (abs(stamp - seconds), stamp))


def _summary(note: sqlite3.Row | None) -> dict:
    return json.loads(note["summary"]) if note is not None and note["summary"] else {}


def candidates(conn: sqlite3.Connection, bulletin_id: int, min_relevance: float) -> list[tuple[sqlite3.Row, sqlite3.Row]]:
    """Bugünün önerilebilir videoları, puana göre: (haber, video maddesi).

    İlgi puanı eşiğin altındaki, daha önce önerilmiş ya da "izlemeye değmez" denmiş video aday olmaz.
    """
    sections = repo_bulletins.entries(conn, bulletin_id)
    ids = [*sections.get(SECTION, []), *sections.get("rest", [])]
    stories = [s for s in repo_stories.get_many(conn, ids).values()
               if s["kind"] == "video" and s["is_tech"] != 0 and (s["relevance"] or 0) >= min_relevance]
    result = []
    for story in sorted(stories, key=lambda s: (-(s["score"] or 0), s["id"])):
        items = repo_stories.items_of(conn, story["id"])
        item = next((i for i in items if i["id"] == story["canonical_item_id"] and i["kind"] == "video"),
                    next((i for i in items if i["kind"] == "video"), None))
        if item is None:
            continue
        note = note_of(conn, item["id"])
        if note is not None and note["recommended_bulletin_id"] not in (None, bulletin_id):
            continue
        if _summary(note).get("izlemeye_deger") == NOT_WORTH:
            continue
        result.append((story, item))
    return result


async def summarize(ctx: RunContext, story: sqlite3.Row, item: sqlite3.Row) -> dict:
    """Videonun özetini yazar ve video_notes içine kaydeder. Model hatası LLMError olarak yükselir."""
    conn, cfg = ctx.conn, ctx.cfg
    note = await load_transcript(ctx, item)
    existing = _summary(note)
    if existing:
        return existing
    transcript = note["transcript"] if note is not None and note["transcript_status"] == "ok" else None
    kept = repo_items.extra_of(repo_items.get(conn, item["id"])).get("transcript_minutes")
    if transcript:
        state = f"zaman damgalı dökümün ilk {kept} dakikası" if kept else "zaman damgalı tam döküm"
    else:
        state = "döküm yok, yalnızca video açıklaması"
    out = await run_task(conn, "video", {
        "profil": profile.profile_text(conn, cfg), "dokum_durumu": state, "baslik": item["title"],
        "kanal": item["source_name"], "dokum": transcript or item["snippet"] or item["title"],
    }, bulletin_id=ctx.bulletin.id, cfg=cfg)
    summary = out.model_dump()
    stamps = stamps_of(transcript)
    if stamps:
        if summary["en_iyi_bolum"]:
            summary["en_iyi_bolum"]["saniye"] = snap(summary["en_iyi_bolum"]["saniye"], stamps)
        for chapter in summary["bolumler"]:
            chapter["saniye"] = snap(chapter["saniye"], stamps)
        summary["bolumler"].sort(key=lambda c: c["saniye"])
    else:
        # Döküm yokken dakika önerisi verilmez; model yine de sayı döndürdüyse kullanılmaz.
        summary["en_iyi_bolum"], summary["bolumler"] = None, []
    summary["has_transcript"] = bool(stamps)
    summary["read_minutes"] = kept if stamps else None
    if registry.fake_mode():
        summary["fake"] = True
    if note is None:
        _save_note(conn, item["id"], "none", None, None)      # günlük altyazı sınırı dolmuştu
    conn.execute("UPDATE video_notes SET summary=?, updated_at=? WHERE item_id=?",
                 (json.dumps(summary, ensure_ascii=False), timeutil.iso(), item["id"]))
    return summary


def recommended(conn: sqlite3.Connection, bulletin_id: int) -> int | None:
    """Bültenin "Günün videosu" haberi."""
    ids = repo_bulletins.entries(conn, bulletin_id).get(SECTION, [])
    return ids[0] if ids else None


async def pick_daily(ctx: RunContext) -> int | None:
    """Günün videosunu seçer; haber kimliğini döndürür. Günde en çok bir öneri."""
    conn, enrich = ctx.conn, ctx.cfg.settings.enrich
    if not enrich.video_enabled or ctx.bulletin.stats.get("video_checked"):
        return recommended(conn, ctx.bulletin.id)
    for story, item in candidates(conn, ctx.bulletin.id, enrich.video_min_relevance)[:MAX_ATTEMPTS]:
        try:
            summary = await summarize(ctx, story, item)
        except LLMError as exc:
            # Video yalnızca başlıkla listelenir; hat aynı bülten için yeniden çalışırsa bir kez daha denenir.
            logger.warning("video özeti yazılamadı (haber %s): %s", story["id"], exc)
            return None
        if summary["izlemeye_deger"] == NOT_WORTH:
            continue
        conn.execute("UPDATE video_notes SET recommended_bulletin_id=? WHERE item_id=?", (ctx.bulletin.id, item["id"]))
        sections = repo_bulletins.entries(conn, ctx.bulletin.id)
        sections["rest"] = [sid for sid in sections.get("rest", []) if sid != story["id"]]
        sections[SECTION] = [story["id"]]
        repo_bulletins.replace_entries(conn, ctx.bulletin.id, sections)
        repo_bulletins.update_stats(conn, ctx.bulletin, video_checked=True)
        return story["id"]
    repo_bulletins.update_stats(conn, ctx.bulletin, video_checked=True)
    return None


def view(conn: sqlite3.Connection, story_id: int) -> VideoView | None:
    """Önerilen videonun şablon görünümü. Özeti yoksa None."""
    story = repo_stories.get(conn, story_id)
    items = repo_stories.items_of(conn, story_id) if story else []
    for item in items:
        summary = _summary(note_of(conn, item["id"]))
        if not summary:
            continue
        extra = repo_items.extra_of(item)
        duration = extra.get("duration_s")
        return VideoView(
            item_id=item["id"], story_id=story_id, title=item["title"], url=item["url"],
            channel=item["source_name"], summary=summary["ozet"], video_id=extra.get("video_id"),
            minutes=max(1, round(duration / 60)) if duration else None, level=summary.get("seviye"),
            learn=list(summary.get("ogreneceklerin") or []), best=summary.get("en_iyi_bolum"),
            chapters=list(summary.get("bolumler") or []), has_transcript=bool(summary.get("has_transcript")),
            read_minutes=summary.get("read_minutes"))
    return None


def toggle_watched(conn: sqlite3.Connection, item_id: int) -> bool:
    """İzlendi durumunu aç-kapa yapar, yeni durumu döndürür. Önerilmemiş video LookupError."""
    note = note_of(conn, item_id)
    if note is None:
        raise LookupError(f"video kaydı yok: {item_id}")
    watched = note["watched_at"] is None
    conn.execute("UPDATE video_notes SET watched_at=? WHERE item_id=?", (timeutil.iso() if watched else None, item_id))
    repo_misc.add_event(conn, "watched", ref_type="item", ref_id=item_id, data={"on": watched})
    return watched
