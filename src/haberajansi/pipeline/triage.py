"""Ön değerlendirme: bekleyen haberler 20'lik gruplarla modele verilir (docs/01 Ö3)."""
from __future__ import annotations

import json
import sqlite3

from haberajansi import log
from haberajansi.db import repo_items, repo_misc, repo_stories
from haberajansi.llm import registry
from haberajansi.llm.base import AuthError, BudgetExceeded, LLMError
from haberajansi.llm.runner import run_task
from haberajansi.llm.schemas import TriageItem
from haberajansi.personalization import profile, tags
from haberajansi.pipeline.run import RunContext
from haberajansi.text import htmlutil

logger = log.get("triage")

SNIPPET_CHARS = 300
# Model değerlendiremezse kullanılan güvenli varsayılanlar.
DEFAULT_RELEVANCE = 3
DEFAULT_CATEGORY = "diger"
SIGNALS = ("hn_points", "reddit_rank", "hf_upvotes")


def candidate(story: sqlite3.Row, items: list[sqlite3.Row]) -> dict:
    """Modele verilen aday kaydı (docs/04 bölüm 8.1)."""
    main = next((i for i in items if i["id"] == story["canonical_item_id"]), items[0])
    signals: dict[str, int] = {}
    for item in items:
        extra = repo_items.extra_of(item)
        for key in SIGNALS:
            value = extra.get(key)
            if value is not None:
                better = min if key == "reddit_rank" else max
                signals[key] = better(signals[key], value) if key in signals else value
    snippet = main["snippet"] or next((i["snippet"] for i in items if i["snippet"]), "") or ""
    return {"id": story["id"], "title": story["title"],
            "sources": list(dict.fromkeys(i["source_name"] for i in items)), "kind": story["kind"],
            "snippet": htmlutil.truncate(snippet, SNIPPET_CHARS), "signals": signals}


def _save_default(ctx: RunContext, story: sqlite3.Row) -> None:
    repo_stories.save_triage(ctx.conn, story["id"], status="failed", is_tech=True, relevance=DEFAULT_RELEVANCE,
                             category=DEFAULT_CATEGORY, tags=[], title_tr=story["title"], one_liner_tr=None,
                             actionable=False, fake=False)


def _save(ctx: RunContext, story: sqlite3.Row, item: TriageItem, known_tags: set[str], fake: bool) -> None:
    # Sözlükte olmayan etiket atılır; yeni konu önerisi olay olarak kaydedilir.
    kept = [t for t in item.tags if t in known_tags]
    repo_stories.save_triage(ctx.conn, story["id"], status="ok", is_tech=item.is_tech, relevance=item.relevance,
                             category=item.category, tags=kept, title_tr=item.title_tr,
                             one_liner_tr=item.one_liner_tr, actionable=item.actionable, fake=fake)
    suggestion = (item.new_tag or "").strip().lower()
    if suggestion and suggestion not in known_tags:
        repo_misc.add_event(ctx.conn, "tag_suggestion", ref_type="story", ref_id=story["id"],
                            data={"tag": suggestion})


async def _ask(ctx: RunContext, batch: list[sqlite3.Row], items: dict[int, list[sqlite3.Row]],
               variables: dict[str, str]) -> dict[int, TriageItem]:
    payload = [candidate(story, items[story["id"]]) for story in batch]
    out = await run_task(ctx.conn, "triage", {**variables, "adaylar_json": json.dumps(payload, ensure_ascii=False)},
                         bulletin_id=ctx.bulletin.id, cfg=ctx.cfg)
    wanted = {s["id"] for s in batch}
    return {item.id: item for item in out.items if item.id in wanted}


async def step_triage(ctx: RunContext) -> None:
    conn, cfg = ctx.conn, ctx.cfg
    window_ids = repo_stories.window_story_ids(conn, ctx.bulletin.window_start)
    pending = [s for s in repo_stories.get_many(conn, window_ids).values()
               if s["triage_status"] == "pending" and s["kind"] != "digest"]
    pending.sort(key=lambda s: s["id"])
    items = repo_stories.items_by_story(conn, [s["id"] for s in pending])
    dictionary = tags.dictionary(conn, cfg)
    known_tags = {t.key for t in dictionary}
    variables = {"profil": profile.profile_text(conn, cfg), "etiket_sozlugu": tags.prompt_lines(dictionary)}
    fake = registry.fake_mode()
    size = cfg.settings.bulletin.triage_batch
    ok = failed = 0
    stopped: str | None = None            # kota ya da anahtar sorunu: kalan gruplar için model çağrılmaz
    for start in range(0, len(pending), size):
        batch = pending[start:start + size]
        results: dict[int, TriageItem] = {}
        if stopped is None:
            try:
                results = await _ask(ctx, batch, items, variables)
                missing = [s for s in batch if s["id"] not in results]
                if missing and len(missing) < len(batch):
                    # Yanıtta eksik kalan kimlikler bir kez daha istenir.
                    results.update(await _ask(ctx, missing, items, variables))
            except (BudgetExceeded, AuthError) as exc:
                stopped = str(exc)
                logger.warning("değerlendirme durdu: %s", exc)
            except LLMError as exc:
                logger.warning("değerlendirme grubu başarısız: %s", exc)
        for story in batch:
            if story["id"] in results:
                _save(ctx, story, results[story["id"]], known_tags, fake)
                ok += 1
            else:
                _save_default(ctx, story)
                failed += 1
    ctx.stat(triaged=ok, triage_failed=failed)
    if failed and not ok:
        # Model hiç yanıt vermedi: bülten özetsiz (ham) hazırlanır.
        ctx.stat(model_unavailable=stopped or "model yanıt vermedi")
