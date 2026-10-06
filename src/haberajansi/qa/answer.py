"""Soru yanıtlama: habere yanıtla soru ve arşivden yanıt (docs/01 Ö15, docs/04 bölüm 8.11 ve 8.12).

Model yalnızca kendisine verilen metni okur; bağlantılar ve kaynak numaraları koddan gelir.
"""
from __future__ import annotations

import json
import re
import sqlite3

from haberajansi import log, timeutil
from haberajansi.bot import render
from haberajansi.bot.context import BotContext
from haberajansi.config import Config
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.personalization import profile
from haberajansi.pipeline import compose, deepread
from haberajansi.qa import index, search
from haberajansi.qa.search import Hit

logger = log.get("qa")

# Tek bir habere bağlı bülten mesajları: bölüm → ref_id'nin anlamı.
STORY_SECTIONS = ("must", "video")
_REF = re.compile(r"\s*\[(\d+)\]")


# --- günlük sınır ve kayıt ---

def asked_today(conn: sqlite3.Connection) -> int:
    """Bugün modele sorulan soru sayısı."""
    return int(conn.execute("SELECT COUNT(*) FROM qa_log WHERE at >= ?", (timeutil.iso(timeutil.day_start()),)).fetchone()[0])


def limit_reached(conn: sqlite3.Connection, cfg: Config) -> bool:
    return asked_today(conn) >= cfg.settings.qa.max_per_day


def _log(conn: sqlite3.Connection, kind: str, question: str, answer: str | None, story_ids: list[int]) -> None:
    conn.execute("INSERT INTO qa_log(at, kind, question, answer, story_ids) VALUES(?, ?, ?, ?, ?)",
                 (timeutil.iso(), kind, question, answer, json.dumps(story_ids)))


# --- habere yanıt ---

def story_for_message(conn: sqlite3.Connection, message_id: int | None) -> int | None:
    """Yanıtlanan Telegram mesajı tek bir habere bağlıysa o haberin kimliği."""
    if message_id is None:
        return None
    row = repo_bulletins.message_by_telegram_id(conn, message_id)
    if row is None or row["ref_id"] is None:
        return None
    if row["section"] in STORY_SECTIONS:
        return int(row["ref_id"])
    if row["section"] == "try":
        task = conn.execute("SELECT story_id FROM try_tasks WHERE id=?", (row["ref_id"],)).fetchone()
        return int(task["story_id"]) if task else None
    return None


def item_context(conn: sqlite3.Connection, cfg: Config, story: sqlite3.Row) -> tuple[str, str]:
    """(özet, metin): haberin özeti ile topluluk özeti ve okunmuş metni (videoda altyazı dökümü)."""
    summary = "\n".join(part for part in (story["one_liner_tr"] or "", index.brief_text(story)) if part) or "(özet yok)"
    limit = cfg.settings.qa.item_context_chars
    text, _, _ = deepread.story_text(conn, story, limit)
    if not text and story["kind"] == "video":
        note = conn.execute("SELECT transcript FROM video_notes WHERE item_id=?", (story["canonical_item_id"],)).fetchone()
        text = (note["transcript"] or "")[:limit] if note else ""
    return summary, text or index.content_text(conn, story)[:limit] or "(haberin tam metni okunamadı)"


async def answer_item(ctx: BotContext, story_id: int, question: str, reply_to: int | None = None) -> None:
    """Bir haber hakkındaki soruyu o haberin bağlamıyla yanıtlar; yanıt kullanıcının mesajına yanıt olarak gider."""
    conn, cfg = ctx.conn, ctx.cfg
    story = repo_stories.get(conn, story_id)
    views = compose.story_views(conn, [story_id]) if story is not None else []
    if not views:
        await answer_archive(ctx, question, reply_to)
        return
    if limit_reached(conn, cfg):
        await ctx.messenger.send(render.qa_limit(cfg.settings.qa.max_per_day), reply_to=reply_to)
        return
    summary, text = item_context(conn, cfg, story)
    limit = cfg.settings.qa.answer_max_chars
    try:
        out = await run_task(conn, "qa_item", {
            "profil": profile.profile_text(conn, cfg), "en_cok_karakter": str(limit), "soru": question,
            "baslik": views[0].title, "ozet": summary, "metin": text}, cfg=cfg)
    except LLMError as exc:
        logger.warning("haber sorusu yanıtlanamadı: %s", exc)
        _log(conn, "item", question, None, [story_id])
        await ctx.messenger.send(render.qa_unavailable(), reply_to=reply_to)
        return
    _log(conn, "item", question, out.yanit, [story_id])
    await ctx.messenger.send(render.qa_item_answer(out.yanit, views[0].title, views[0].url, limit), reply_to=reply_to)


# --- arşivden yanıt ---

def chunks(cfg: Config, hits: list[Hit]) -> str:
    """Modele verilen numaralı arşiv parçaları: başlık, kaynak, tarih, tek satır ve metinden eşleşen parça."""
    limit = cfg.settings.qa.chunk_chars
    parts = []
    for number, hit in enumerate(hits, start=1):
        when = f", {timeutil.format_date_tr(hit.date, weekday=False)}" if hit.date else ""
        body = "\n".join(part for part in (hit.one_liner or "", hit.snippet) if part)[:limit]
        parts.append(f"[{number}] {hit.title} ({hit.source}{when})\n{body}".rstrip())
    return "\n\n".join(parts)


def cited(answer: str, listed: list[int], count: int) -> tuple[str, list[int]]:
    """Yanıttaki kaynak numaraları: girdide olmayan numara metinden atılır; (metin, geçerli numaralar)."""
    used: list[int] = []

    def keep(match: re.Match[str]) -> str:
        number = int(match.group(1))
        if 1 <= number <= count:
            used.append(number)
            return match.group(0)
        return ""

    text = _REF.sub(keep, answer).strip()
    valid = sorted({*used, *(n for n in listed if 1 <= n <= count)})
    return text, valid


async def answer_archive(ctx: BotContext, question: str, reply_to: int | None = None) -> None:
    """Arşivde arar, en ilgili haberleri modele verir. Sonuç yoksa model çağrılmaz."""
    conn, cfg = ctx.conn, ctx.cfg
    hits = search.search(conn, question, cfg.settings.qa.retrieve_k)
    if not hits:
        await ctx.messenger.send(render.qa_not_found(), reply_to=reply_to)
        return
    if limit_reached(conn, cfg):
        await ctx.messenger.send(render.qa_limit(cfg.settings.qa.max_per_day), reply_to=reply_to)
        return
    limit = cfg.settings.qa.answer_max_chars
    ids = [hit.story_id for hit in hits]
    try:
        out = await run_task(conn, "qa_archive", {"en_cok_karakter": str(limit), "soru": question,
                                                  "parcalar": chunks(cfg, hits)}, cfg=cfg)
    except LLMError as exc:
        logger.warning("arşiv sorusu yanıtlanamadı: %s", exc)
        _log(conn, "archive", question, None, ids)
        # Model yokken arama sonuçları listelenir (docs/04 bölüm 7).
        await ctx.messenger.send(render.search_results(question, hits, intro=render.qa_fallback_intro()), reply_to=reply_to)
        return
    text, numbers = cited(out.yanit, out.kaynaklar, len(hits))
    _log(conn, "archive", question, text, [hits[n - 1].story_id for n in numbers])
    sources = [(n, hits[n - 1].title, hits[n - 1].url) for n in numbers]
    await ctx.messenger.send(render.qa_archive_answer(text, sources, limit), reply_to=reply_to)


async def handle_text(ctx: BotContext, text: str, *, replied_to: int | None = None, message_id: int | None = None) -> None:
    """Komut olmayan düz metin (docs/05 bölüm 7): bülten mesajına yanıtsa o haberin sorusu, değilse arşiv sorusu."""
    question = text.strip()
    if not question:
        return
    story_id = story_for_message(ctx.conn, replied_to)
    if story_id is not None:
        await answer_item(ctx, story_id, question, message_id)
    else:
        await answer_archive(ctx, question, message_id)
