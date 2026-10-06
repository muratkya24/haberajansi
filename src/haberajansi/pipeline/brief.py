"""Ana özetler ve "göz at" satırlarının iyileştirilmesi (docs/01 Ö5, docs/04 bölüm 8.4 ve 8.5)."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence

from haberajansi import log
from haberajansi.config import Config
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm import registry, usage
from haberajansi.llm.base import AuthError, BudgetExceeded, LLMError
from haberajansi.llm.runner import run_task
from haberajansi.personalization import profile
from haberajansi.pipeline import deepread
from haberajansi.pipeline.run import RunContext
from haberajansi.text import extract

logger = log.get("brief")

# Güven düzeyleri, düşükten yükseğe; isteme giren durum cümleleri (docs/04 bölüm 8.4).
CONFIDENCE = ("baslik", "kismi", "tam")
STATUS_TEXT = {"tam": "tam metin", "kismi": "metnin ilk bölümü (kesildi)", "baslik": "yalnızca başlık ve kısa özet"}
MAX_OTHER_TITLES = 6


def code_confidence(status: str, truncated: bool) -> str:
    """Kodun bildiği okuma durumu: tam metin, kısmi (kısa ya da kesilmiş) ya da yalnızca başlık."""
    if status == "ok":
        return "kismi" if truncated else "tam"
    return "kismi" if status == "partial" else "baslik"


def lower_confidence(a: str, b: str) -> str:
    return min(a, b, key=CONFIDENCE.index)


def _headline_text(story: sqlite3.Row, items: Sequence[sqlite3.Row]) -> str:
    snippet = next((i["snippet"] for i in items if i["id"] == story["canonical_item_id"] and i["snippet"]),
                   next((i["snippet"] for i in items if i["snippet"]), ""))
    return f"{story['title']}\n\n{snippet}".strip()


def brief_variables(conn: sqlite3.Connection, cfg: Config, story: sqlite3.Row) -> tuple[dict[str, str], str, str, str]:
    """Özet isteminin değişkenleri ve okuma durumu: (değişkenler, metin, durum, güven)."""
    items = repo_stories.items_of(conn, story["id"])
    main = next((i for i in items if i["id"] == story["canonical_item_id"]), items[0])
    text, status, truncated = deepread.story_text(conn, story, cfg.settings.bulletin.deep_read_max_chars)
    confidence = code_confidence(status, truncated)
    others = [f"- {i['title']} ({i['source_name']})" for i in items if i["id"] != main["id"]][:MAX_OTHER_TITLES]
    variables = {
        "profil": profile.profile_text(conn, cfg),
        "metin_durumu": STATUS_TEXT[confidence],
        "baslik": story["title"],
        "kaynak": main["source_name"],
        "diger_basliklar": "\n".join(others) or "-",
        "metin": text if confidence != "baslik" else _headline_text(story, items),
    }
    return variables, text, status, confidence


async def write_brief(ctx: RunContext, story: sqlite3.Row) -> bool:
    """Tek haberin özetini yazar ve kaydeder. Hata durumunda brief_status='failed' olur ve hata yükselir."""
    conn, cfg = ctx.conn, ctx.cfg
    variables, text, status, confidence = brief_variables(conn, cfg, story)
    try:
        out = await run_task(conn, "brief", variables, bulletin_id=ctx.bulletin.id, cfg=cfg)
    except LLMError:
        repo_stories.save_brief(conn, story["id"], None, "failed")
        raise
    brief = out.model_dump()
    # Model kendini fazla güvenli gösterebilir; kodun bildiği durumla düşük olan kullanılır.
    brief["guven"] = lower_confidence(confidence, out.guven)
    brief["content_status"] = status
    brief["minutes"] = extract.reading_minutes(text) if text else None
    repo_stories.save_brief(conn, story["id"], brief, "ok")
    if registry.fake_mode():
        conn.execute("UPDATE stories SET fake=1 WHERE id=?", (story["id"],))
    return True


async def write_briefs(ctx: RunContext, story_ids: Sequence[int]) -> tuple[int, int]:
    """"Mutlaka oku" haberlerinin özetleri. Yazılmış özet yeniden istenmez. (yazılan, başarısız) döndürür."""
    ok = failed = 0
    stopped = False
    stories = repo_stories.get_many(ctx.conn, list(story_ids))
    for story_id in story_ids:
        story = stories.get(story_id)
        if story is None or story["brief_status"] == "ok":
            continue
        if stopped:
            repo_stories.save_brief(ctx.conn, story_id, None, "failed")
            failed += 1
            continue
        try:
            await write_brief(ctx, story)
            ok += 1
        except LLMError as exc:
            logger.warning("özet yazılamadı (haber %s): %s", story_id, exc)
            failed += 1
            stopped = isinstance(exc, (BudgetExceeded, AuthError))
    return ok, failed


async def refine_skim(ctx: RunContext, story_ids: Sequence[int]) -> int:
    """"Göz at" satırlarını yazıların ilk bölümüne bakarak tek çağrıyla düzeltir. Değişen satır sayısı döner."""
    conn, bulletin = ctx.conn, ctx.cfg.settings.bulletin
    if not bulletin.refine_skim or not story_ids or ctx.bulletin.stats.get("skim_refined"):
        return 0
    stories = repo_stories.get_many(conn, list(story_ids))
    payload = []
    for story_id in story_ids:
        story = stories[story_id]
        text, _, _ = deepread.story_text(conn, story, bulletin.skim_refine_chars)
        if not text:
            text = _headline_text(story, repo_stories.items_of(conn, story_id))[:bulletin.skim_refine_chars]
        payload.append({"id": story_id, "title_tr": story["title_tr"] or story["title"],
                        "one_liner_tr": story["one_liner_tr"] or "", "text": text})
    try:
        out = await run_task(conn, "skim_refine", {"haberler_json": json.dumps(payload, ensure_ascii=False)},
                             bulletin_id=ctx.bulletin.id, cfg=ctx.cfg)
    except LLMError as exc:
        logger.warning("göz at satırları iyileştirilemedi, eskileri kalıyor: %s", exc)
        return 0
    wanted = set(story_ids)
    changed = 0
    for item in out.items:
        if item.id in wanted:
            repo_stories.save_lines(conn, item.id, item.title_tr, item.one_liner_tr)
            changed += 1
    repo_bulletins.update_stats(conn, ctx.bulletin, skim_refined=True)
    return changed


async def step_enrich(ctx: RunContext) -> None:
    """Zenginleştirme: işler birbirinden bağımsızdır, biri düşerse diğerleri sürer."""
    if ctx.bulletin.stats.get("model_unavailable"):
        return                                   # ham bülten: model işi yapılmaz
    sections = repo_bulletins.entries(ctx.conn, ctx.bulletin.id)
    must, skim = sections.get("must", []), sections.get("skim", [])
    refine = ctx.cfg.settings.bulletin.refine_skim
    try:
        ctx.stat(deep_read=await deepread.deep_read(ctx, [*must, *(skim if refine else [])]))
    except Exception:
        logger.exception("tam metin okuma başarısız")
    try:
        ok, failed = await write_briefs(ctx, must)
        ctx.stat(briefs=ok, briefs_failed=failed)
    except Exception:
        logger.exception("özet aşaması başarısız")
    # İsteğe bağlı işler: günlük sınıra yaklaşıldıysa sırayla atlanır, özetlere yer kalır (docs/01 D2).
    skipped: list[str] = []

    def allowed(name: str) -> bool:
        if registry.fake_mode() or not usage.near_daily_limit(ctx.conn, ctx.cfg.models.limits):
            return True
        skipped.append(name)
        return False

    try:
        if allowed("skim_refine"):
            ctx.stat(skim_changed=await refine_skim(ctx, skim))
    except Exception:
        logger.exception("göz at iyileştirmesi başarısız")
    try:
        from haberajansi.pipeline import community

        if allowed("community"):
            ctx.stat(community=await community.summarize(ctx, must))
    except Exception:
        logger.exception("topluluk özeti başarısız")
    try:
        from haberajansi.pipeline import tryit

        if allowed("try"):
            ctx.stat(try_task=await tryit.make_task(ctx))
    except Exception:
        logger.exception("bunu dene görevi başarısız")
    try:
        from haberajansi.pipeline import video

        if allowed("video"):
            ctx.stat(video=await video.pick_daily(ctx))
    except Exception:
        logger.exception("video özeti başarısız")
    ctx.stat(optional_skipped=skipped)
