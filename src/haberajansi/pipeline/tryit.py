"""Bunu dene: günün haberlerinden birine bağlı küçük uygulama görevi (docs/01 Ö8)."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence

from haberajansi import log, timeutil
from haberajansi.bot.render import TryView
from haberajansi.db import repo_bulletins, repo_misc, repo_stories
from haberajansi.llm import registry
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.llm.schemas import normalize_category
from haberajansi.personalization import profile
from haberajansi.pipeline import deepread
from haberajansi.pipeline.run import RunContext

logger = log.get("tryit")

CATEGORIES = ("yapay_zeka", "yazilim")
STATUS_BY_CODE = {"d": "done", "s": "skipped"}


def pick_candidate(conn: sqlite3.Connection, story_ids: Sequence[int]) -> sqlite3.Row | None:
    """Üst kademe haberleri arasından "denenebilir" işaretli, uygun kategorideki en yüksek puanlı haber."""
    stories = [s for s in repo_stories.get_many(conn, list(story_ids)).values()
               if s["actionable"] and normalize_category(s["category"]) in CATEGORIES]
    return min(stories, key=lambda s: (-(s["score"] or 0), s["id"])) if stories else None


def task_for_bulletin(conn: sqlite3.Connection, bulletin_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM try_tasks WHERE bulletin_id=? ORDER BY id DESC LIMIT 1",
                        (bulletin_id,)).fetchone()


def view(conn: sqlite3.Connection, task: sqlite3.Row) -> TryView:
    payload = json.loads(task["payload"])
    story = repo_stories.get(conn, task["story_id"])
    return TryView(task_id=task["id"], title=payload["baslik"], minutes=payload["sure_dk"],
                   story_title=(story["title_tr"] or story["title"]) if story else "",
                   requirements=payload.get("gereksinimler") or [], steps=payload.get("adimlar") or [],
                   expected=payload.get("beklenen_sonuc") or "", learned=payload.get("ogrenilen") or "")


def decide(conn: sqlite3.Connection, task_id: int, code: str) -> tuple[sqlite3.Row, bool]:
    """Görevi yapıldı ya da geçildi diye işaretler. Karar verilmiş ya da olmayan görev LookupError."""
    task = conn.execute("SELECT * FROM try_tasks WHERE id=?", (task_id,)).fetchone()
    if task is None or task["status"] != "offered":
        raise LookupError(f"bekleyen görev yok: {task_id}")
    status = STATUS_BY_CODE[code]
    conn.execute("UPDATE try_tasks SET status=?, decided_at=? WHERE id=?", (status, timeutil.iso(), task_id))
    repo_misc.add_event(conn, f"try_{status}", ref_type="try_task", ref_id=task_id)
    return task, status == "done"


async def make_task(ctx: RunContext) -> int | None:
    """Günün görevini üretir; görev kimliğini döndürür. Günde en çok bir kez denenir."""
    conn, cfg = ctx.conn, ctx.cfg
    if not cfg.settings.enrich.try_enabled or ctx.bulletin.stats.get("try_checked"):
        existing = task_for_bulletin(conn, ctx.bulletin.id)
        return existing["id"] if existing else None
    sections = repo_bulletins.entries(conn, ctx.bulletin.id)
    story = pick_candidate(conn, [*sections.get("must", []), *sections.get("skim", [])])
    if story is None:
        return None
    await deepread.deep_read(ctx, [story["id"]])
    text, _, _ = deepread.story_text(conn, story, cfg.settings.bulletin.deep_read_max_chars)
    try:
        out = await run_task(conn, "try", {"profil": profile.profile_text(conn, cfg), "baslik": story["title"],
                                           "metin": text or story["title"]},
                             bulletin_id=ctx.bulletin.id, cfg=cfg)
    except LLMError as exc:
        logger.warning("görev yazılamadı (haber %s): %s", story["id"], exc)
        return None
    repo_bulletins.update_stats(conn, ctx.bulletin, try_checked=True)
    if not out.uygun:
        return None
    payload = out.model_dump()
    if registry.fake_mode():
        payload["fake"] = True
    # Silinen kuru çalıştırma bültenlerinden kalan sahipsiz öneriler birikmesin.
    conn.execute("DELETE FROM try_tasks WHERE bulletin_id IS NULL AND status='offered'")
    cur = conn.execute("INSERT INTO try_tasks(story_id, bulletin_id, created_at, payload) VALUES(?, ?, ?, ?)",
                       (story["id"], ctx.bulletin.id, timeutil.iso(), json.dumps(payload, ensure_ascii=False)))
    return int(cur.lastrowid)
