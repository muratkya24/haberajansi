"""Öğrenme yolu: gelecek hafta için tek tema ve üç adım (docs/01 Ö12, docs/04 bölüm 8.10).

Yazı ve video haftanın haberlerinden seçilir. Model kimlik numarası döndürür, bağlantıyı kod ekler.
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from datetime import timedelta
from typing import Any

from haberajansi import log, timeutil
from haberajansi.bot import keyboards, render
from haberajansi.config import Config
from haberajansi.db import repo_misc, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.personalization import profile, tags
from haberajansi.pipeline import compose
from haberajansi.pipeline.run import RunContext
from haberajansi.weekly import run as weekly_run
from haberajansi.weekly import top10

logger = log.get("weekly")

SECTION = "learning"
LABEL = "Öğrenme yolu"
MAX_ARTICLES, MAX_VIDEOS = 15, 8
ARTICLE_KINDS = ("article", "post", "paper")
TAG_WINDOW_DAYS, TOP_TAGS = 28, 5
WORDS_PER_MINUTE = 200
STEPS = (1, 2, 3)
EVENT_STEP = "path_step_done"


class Closed(LookupError):
    """Yol kapanmış ya da yok; düğme artık geçerli değil."""


# --- adaylar ve girdi ---

def _minutes(story: sqlite3.Row, main: sqlite3.Row | None) -> int | None:
    """Okuma ya da izleme süresi: özetin dakikası, metnin kelime sayısı ya da videonun süresi."""
    brief = repo_stories.json_field(story, "brief")
    if brief.get("minutes"):
        return int(brief["minutes"])
    if main is None:
        return None
    if story["kind"] == "video":
        seconds = json.loads(main["extra"] or "{}").get("duration_s")
        return max(1, round(seconds / 60)) if seconds else None
    words = len((main["content_text"] or "").split())
    return max(1, round(words / WORDS_PER_MINUTE)) if words else None


def candidates(conn: sqlite3.Connection, story_ids: list[int]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(aday yazılar, aday videolar): haftanın en yüksek puanlı 15 yazısı ve en çok 8 videosu."""
    stories = top10.ranked(conn, story_ids)
    items = repo_stories.items_by_story(conn, [s["id"] for s in stories])
    articles: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    for story in stories:
        main = next((i for i in items[story["id"]] if i["id"] == story["canonical_item_id"]), None)
        entry = {"id": story["id"], "baslik": story["title_tr"] or story["title"],
                 "etiketler": repo_stories.tags_of(story), "dk": _minutes(story, main)}
        if story["kind"] == "video" and len(videos) < MAX_VIDEOS:
            videos.append(entry)
        elif story["kind"] in ARTICLE_KINDS and len(articles) < MAX_ARTICLES:
            articles.append(entry)
    return articles, videos


def tag_distribution(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """Son dört haftada okunan ve beğenilen haberlerin etiket sayıları, en çoktan aza."""
    since = timeutil.iso(timeutil.now() - timedelta(days=TAG_WINDOW_DAYS))
    rows = conn.execute("SELECT story_id, read_at, vote, voted_at FROM story_state WHERE read_at >= ? "
                        "OR (vote = 1 AND voted_at >= ?)", (since, since)).fetchall()
    counts: Counter[str] = Counter()
    stories = repo_stories.get_many(conn, [r["story_id"] for r in rows])
    for row in rows:
        story = stories.get(row["story_id"])
        if story is None:
            continue
        weight = int(bool(row["read_at"] and row["read_at"] >= since)) + int(row["vote"] == 1 and (row["voted_at"] or "") >= since)
        for tag in repo_stories.tags_of(story):
            counts[tag] += weight
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_TAGS]


# --- kayıtlı yol ---

def active(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """Güncel yol: kapanmamış en yeni kayıt."""
    return conn.execute("SELECT * FROM learning_paths WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()


def get(conn: sqlite3.Connection, path_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM learning_paths WHERE id=?", (path_id,)).fetchone()


def payload_of(row: sqlite3.Row) -> dict[str, Any]:
    return json.loads(row["payload"] or "{}")


def view(conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
    """Şablonun alanları. Başlık ve bağlantılar modelden değil veritabanından gelir."""
    ids = [payload["yazi"]["id"], payload["video"]["id"]]
    found = {v.id: v for v in compose.story_views(conn, ids)}

    def step(entry: dict[str, Any], verb: str) -> dict[str, Any]:
        story = found.get(entry["id"])
        return {"verb": verb, "title": story.title if story else "(arşivde bulunamadı)", "url": story.url if story else None,
                "minutes": entry.get("dk"), "why": entry["neden"]}

    watch = payload["video"].get("tur", "video") == "video"
    return {"theme": payload["tema"], "why": payload["neden"],
            "steps": [step(payload["yazi"], "Oku"), step(payload["video"], "İzle" if watch else "Oku")],
            "project": payload["proje"], "done": set(payload.get("done", []))}


def unfinished(conn: sqlite3.Connection) -> list[str]:
    """Güncel yoldan bitmemiş adımlar, isteme girecek biçimde."""
    row = active(conn)
    if row is None:
        return []
    payload = payload_of(row)
    shown = view(conn, payload)
    lines = [f"{step['verb']}: {step['title']}" for number, step in zip(STEPS, shown["steps"]) if number not in shown["done"]]
    if 3 not in shown["done"]:
        lines.append(f"Yap: {payload['proje']['baslik']}")
    return lines


def save(conn: sqlite3.Connection, week_key: str, payload: dict[str, Any]) -> int:
    """Yeni yolu yazar; önceki yollar kapanır. Aynı haftanın yolu yenilenirse adım durumu sıfırlanır."""
    conn.execute("UPDATE learning_paths SET status='closed' WHERE status='active' AND week_key != ?", (week_key,))
    conn.execute(
        "INSERT INTO learning_paths(week_key, created_at, payload, status) VALUES(?, ?, ?, 'active') "
        "ON CONFLICT(week_key) DO UPDATE SET payload=excluded.payload, created_at=excluded.created_at, status='active'",
        (week_key, timeutil.iso(), json.dumps(payload, ensure_ascii=False)))
    return int(conn.execute("SELECT id FROM learning_paths WHERE week_key=?", (week_key,)).fetchone()[0])


def toggle_step(conn: sqlite3.Connection, path_id: int, step: int) -> tuple[sqlite3.Row, bool]:
    """Adımı aç-kapa yapar; (yol, yeni durum) döndürür. Kapanmış yolda Closed."""
    row = get(conn, path_id)
    if row is None or row["status"] != "active":
        raise Closed(f"yol kapalı: {path_id}")
    if step not in STEPS:
        raise ValueError(f"geçersiz adım: {step}")
    payload = payload_of(row)
    done = set(payload.get("done", []))
    now_done = step not in done
    done.symmetric_difference_update({step})
    payload["done"] = sorted(done)
    conn.execute("UPDATE learning_paths SET payload=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), path_id))
    repo_misc.add_event(conn, EVENT_STEP, ref_type="learning_path", ref_id=path_id, data={"step": step, "done": now_done})
    return get(conn, path_id), now_done  # type: ignore[return-value]


def screen(conn: sqlite3.Connection, row: sqlite3.Row) -> tuple[str, keyboards.Keyboard]:
    """Yolun mesajı ve adım düğmeleri (haftalık rapor ve /ogren aynı görünümü kullanır)."""
    shown = view(conn, payload_of(row))
    return render.learning_message(**shown), keyboards.learning_keyboard(row["id"], shown["done"])


# --- haftalık rapor bölümü ---

def _valid(out: Any, articles: list[dict[str, Any]], videos: list[dict[str, Any]]) -> bool:
    """Dönen kimlikler aday listesinde olmalı (docs/04 bölüm 8.10)."""
    article_ids, video_ids = {a["id"] for a in articles}, {v["id"] for v in videos}
    if out.yazi.id not in article_ids:
        return False
    if out.video.tur == "video":
        return out.video.id in video_ids
    return out.video.id in article_ids and out.video.id != out.yazi.id


async def enrich(ctx: RunContext) -> None:
    conn, cfg = ctx.conn, ctx.cfg
    if SECTION in ctx.bulletin.stats:
        return
    story_ids = top10.week_story_ids(conn, [b.id for b in weekly_run.week_bulletins(ctx)])
    articles, videos = candidates(conn, story_ids)
    if not articles:
        ctx.stat(learning=None)                           # malzeme yok; bölüm bunu söyler
        return
    distribution = tag_distribution(conn)
    pending = unfinished(conn)
    variables = {
        "profil": profile.profile_text(conn, cfg), "odak": ", ".join(tags.focus_tags(conn)) or "seçilmemiş",
        "etiket_dagilimi": ", ".join(f"{tag} ({count})" for tag, count in distribution) or "henüz veri yok",
        "bitmemis": "; ".join(pending) or "yok",
        "aday_yazilar_json": json.dumps(articles, ensure_ascii=False),
        "aday_videolar_json": json.dumps(videos, ensure_ascii=False),
    }
    try:
        out = await run_task(conn, "learning_path", variables, bulletin_id=ctx.bulletin.id, cfg=cfg)
    except LLMError as exc:
        logger.warning("öğrenme yolu yazılamadı: %s", exc)
        ctx.note(render.weekly_section_failed(LABEL))
        return
    if not _valid(out, articles, videos):
        logger.warning("öğrenme yolu geçersiz: model aday listesinde olmayan kimlik döndürdü")
        ctx.note(render.weekly_section_failed(LABEL))
        return
    minutes = {entry["id"]: entry["dk"] for entry in [*articles, *videos]}
    payload = {"tema": out.tema, "neden": out.neden,
               "yazi": {"id": out.yazi.id, "neden": out.yazi.neden, "dk": minutes.get(out.yazi.id)},
               "video": {"id": out.video.id, "tur": out.video.tur, "neden": out.video.neden,
                         "dk": minutes.get(out.video.id)},
               "proje": out.proje.model_dump(), "done": []}
    # Kuru çalıştırma kayıtlı yolu değiştirmez; önizleme rapor kaydındaki kopyadan çizilir.
    path_id = 0 if ctx.dry_run else save(conn, ctx.bulletin.period_key, payload)
    ctx.stat(learning={"path_id": path_id, "payload": payload})


def build(ctx: RunContext) -> list[dict[str, Any]]:
    if SECTION not in ctx.bulletin.stats:
        return []                                         # hazırlanamadı; not başlıkta
    state = ctx.bulletin.stats[SECTION]
    if state is None:
        return [weekly_run.message(SECTION, render.learning_empty())]
    row = get(ctx.conn, state["path_id"]) if state["path_id"] else None
    if row is not None:
        text, keyboard = screen(ctx.conn, row)
        return [weekly_run.message(SECTION, text, keyboard, ref_id=row["id"])]
    shown = view(ctx.conn, state["payload"])
    return [weekly_run.message(SECTION, render.learning_message(**shown), keyboards.learning_keyboard(0, shown["done"]))]


weekly_run.register(weekly_run.Section(SECTION, LABEL, enrich=enrich, compose=build))
