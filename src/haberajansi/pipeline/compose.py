"""Bülten bileşimi: mesajlar veritabanından üretilir ve gönderim kuyruğuna yazılır (docs/05 bölüm 3)."""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence
from typing import Any

from haberajansi import timeutil
from haberajansi.bot import keyboards, render
from haberajansi.bot.messenger import keyboard_to_json
from haberajansi.bot.render import StoryView
from haberajansi.config import Config
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.db.repo_bulletins import Bulletin
from haberajansi.llm import health
from haberajansi.llm.schemas import normalize_category
from haberajansi.personalization import tags
from haberajansi.pipeline import tools, tryit, video
from haberajansi.pipeline.run import RunContext

# "Tümünü göster" listesinin grup sırası: kategoriler, sonra videolar ve bülten sayıları.
GROUP_ORDER = (*render.CATEGORY_LABELS, "video", "digest")
GROUP_LABELS = {**{key: f"{render.CATEGORY_ICONS[key]} {label}" for key, label in render.CATEGORY_LABELS.items()},
                "video": "🎬 Videolar", "digest": "📨 Bültenler"}
RAW_SECTION = "raw"
WORDS_PER_MINUTE = 200
LONG_WINDOW_HOURS = 36
_TAG = re.compile(r"<[^>]+>")


def story_views(conn: sqlite3.Connection, story_ids: Sequence[int]) -> list[StoryView]:
    """Haberlerin şablon görünümleri, verilen sırayla. Bağlantılar modelden değil veritabanından gelir."""
    stories = repo_stories.get_many(conn, list(story_ids))
    items = repo_stories.items_by_story(conn, list(story_ids))
    views = []
    for story_id in story_ids:
        story = stories.get(story_id)
        if story is None or not items[story_id]:
            continue
        own = items[story_id]
        main = next((i for i in own if i["id"] == story["canonical_item_id"]), own[0])
        brief = repo_stories.json_field(story, "brief") or None
        community = repo_stories.json_field(story, "community") or None
        # Topluluk özeti yazıldıysa düğme özetlenen tartışmaya gider.
        discussion = ((community or {}).get("url") or main["discussion_url"]
                      or next((i["discussion_url"] for i in own if i["discussion_url"]), None))
        views.append(StoryView(
            id=story_id, title=story["title_tr"] or story["title"], url=main["url"], source=main["source_name"],
            kind=story["kind"], category=normalize_category(story["category"]), tags=repo_stories.tags_of(story),
            source_count=len({i["source_id"] for i in own}), discussion_url=discussion,
            one_liner=story["one_liner_tr"], minutes=(brief or {}).get("minutes"), brief=brief,
            brief_failed=story["brief_status"] == "failed",
            rerisen=story["delivered_tier"] == "rest", community=community))
    return views


def group_key(view: StoryView) -> str:
    return view.kind if view.kind in ("video", "digest") else view.category


def grouped(views: Sequence[StoryView]) -> list[tuple[str, list[StoryView]]]:
    """Listeyi "Tümünü göster" grup sırasına dizer: (grup adı, haberler)."""
    buckets: dict[str, list[StoryView]] = {}
    for view in views:
        key = group_key(view)
        buckets.setdefault(key if key in GROUP_LABELS else "diger", []).append(view)
    return [(GROUP_LABELS[key], buckets[key]) for key in GROUP_ORDER if key in buckets]


def remaining_ids(sections: dict[str, list[int]]) -> list[int]:
    """"Tümünü göster" listesinde kalanlar: geri kalan haberler ve bülten sayıları."""
    return [*sections.get("rest", []), *sections.get("digest", [])]


def _message(section: str, body: str, keyboard: Any = None, ref_id: int | None = None,
             preview_url: str | None = None) -> dict[str, Any]:
    return {"section": section, "ref_id": ref_id, "body": body, "keyboard": keyboard_to_json(keyboard),
            "preview_url": preview_url}


def _reading_minutes(bodies: Sequence[str]) -> int:
    words = sum(len(_TAG.sub(" ", body).split()) for body in bodies)
    return max(1, round(words / WORDS_PER_MINUTE))


def _span_note(bulletin: Bulletin) -> str | None:
    start, end = timeutil.parse_iso(bulletin.window_start), timeutil.parse_iso(bulletin.window_end)
    if bulletin.stats.get("first_run") or (end - start).total_seconds() <= LONG_WINDOW_HOURS * 3600:
        return None
    return render.window_note(timeutil.to_local(start), timeutil.to_local(end))


def notices(conn: sqlite3.Connection, bulletin: Bulletin) -> list[str]:
    """Başlık notları: hattın notları ve bu bültenin model notları (yedek model, eksik bölüm, kota)."""
    state = health.bulletin_health(conn, bulletin.id)
    # Ham bültende ön değerlendirmenin yanıtsız kaldığı zaten en üstte yazar.
    tasks = [] if bulletin.stats.get("model_unavailable") else [u.task for u in state.unanswered]
    skipped = [render.OPTIONAL_LABELS.get(name, name) for name in bulletin.stats.get("optional_skipped", [])]
    return [*bulletin.notices, *render.model_notes(state.fallbacks, state.quota_models, tasks, budget=state.budget,
                                                   skipped=skipped)]


def _closing(conn: sqlite3.Connection, bulletin: Bulletin, sections: dict[str, list[int]]) -> dict[str, Any] | None:
    rest = story_views(conn, sections.get("rest", []))
    videos = sum(1 for v in rest if v.kind == "video")
    offtopic = len(sections.get("offtopic", []))
    digests = len(sections.get("digest", []))
    text = render.closing(stories=len(rest) - videos, videos=videos, digests=digests, offtopic=offtopic)
    if text is None:
        return None
    keyboard = keyboards.closing_keyboard(bulletin.id, rest=len(rest) + digests, offtopic=offtopic)
    return _message("closing", text, keyboard)


def build_raw(conn: sqlite3.Connection, cfg: Config, bulletin: Bulletin) -> list[dict[str, Any]]:
    """Ham bülten: model yokken başlıklar popülerliğe göre sıralı, özetsiz (docs/01 D3)."""
    sections = repo_bulletins.entries(conn, bulletin.id)
    pool = [sid for name in ("must", "skim", "focus", "tools", RAW_SECTION, "rest") for sid in sections.get(name, [])]
    stories = repo_stories.get_many(conn, pool)
    pool.sort(key=lambda sid: (-(stories[sid]["popularity"] or 0), -(stories[sid]["score"] or 0), sid))
    shown = [sid for sid in pool if stories[sid]["kind"] != "video"][:cfg.settings.bulletin.raw_count]
    sections = {RAW_SECTION: shown, "rest": [sid for sid in pool if sid not in set(shown)],
                "digest": sections.get("digest", []), "offtopic": sections.get("offtopic", [])}
    repo_bulletins.replace_entries(conn, bulletin.id, sections)
    views = story_views(conn, shown)
    for view in views:
        view.title = stories[view.id]["title"]           # değerlendirme yok: özgün başlık
    body = render.raw_bulletin(timeutil.local_now(), str(bulletin.stats.get("model_unavailable")), views,
                               notices(conn, bulletin))
    messages = [_message("raw", body)]
    closing = _closing(conn, bulletin, sections)
    if closing:
        messages.append(closing)
    return messages


def build_messages(conn: sqlite3.Connection, cfg: Config, bulletin: Bulletin) -> list[dict[str, Any]]:
    """Bültenin mesajları, gönderim sırasıyla. İçeriği olmayan bölümün mesajı üretilmez."""
    if bulletin.stats.get("model_unavailable"):
        return build_raw(conn, cfg, bulletin)
    sections = repo_bulletins.entries(conn, bulletin.id)
    focus = tags.focus_tags(conn)
    labels = tags.labels(conn, cfg)
    focus_names = [labels.get(key, key) for key in focus]
    messages: list[dict[str, Any]] = []
    must = story_views(conn, sections.get("must", []))
    for number, view in enumerate(must, start=1):
        # Önemli haberin görseli mesajın üstünde bağlantı önizlemesi olarak görünür.
        messages.append(_message("must", render.must_message(number, view),
                                 keyboards.must_keyboard(view.id, view.url, view.discussion_url), ref_id=view.id,
                                 preview_url=view.url))
    skim = story_views(conn, sections.get("skim", []))
    if skim:
        first = len(must) + 1
        messages.append(_message("skim", render.skim_message(skim, first), keyboards.skim_keyboard(
            [(first + offset, view.id, False) for offset, view in enumerate(skim)])))
    focused = story_views(conn, sections.get("focus", []))
    if focused and focus:
        messages.append(_message("focus", render.focus_message(focus_names, focused)))
    for story_id in sections.get(video.SECTION, []):
        video_view = video.view(conn, story_id)
        if video_view is not None:
            messages.append(_message("video", render.video_message(video_view), keyboards.video_keyboard(
                video_view.item_id, story_id, video_view.url), ref_id=story_id))
    task = tryit.task_for_bulletin(conn, bulletin.id)
    if task is not None:
        messages.append(_message("try", render.try_message(tryit.view(conn, task)),
                                 keyboards.try_keyboard(task["id"]) if task["status"] == "offered" else None,
                                 ref_id=task["id"]))
    tool_views = tools.with_release_names(conn, story_views(conn, sections.get("tools", [])))
    if tool_views:
        messages.append(_message("tools", render.tools_message(tool_views)))
    closing = _closing(conn, bulletin, sections)
    if closing:
        messages.append(closing)
    header = render.header(
        timeutil.local_now(), minutes=_reading_minutes([m["body"] for m in messages if m["section"] != "closing"]),
        items=int(bulletin.stats.get("items_scanned", 0)), stories=int(bulletin.stats.get("stories", 0)),
        top=must, extras=_extras(messages, skim=len(skim), focused=len(focused) if focus else 0,
                                 tools=len(tool_views)),
        focus=focus_names, notices=notices(conn, bulletin), calm=not must, span_note=_span_note(bulletin))
    return [_message("header", header), *messages]


def _extras(messages: Sequence[dict[str, Any]], *, skim: int, focused: int, tools: int) -> list[str]:
    """Başlıktaki "Bültende ayrıca" satırları: öne çıkanların dışında bu bültende ne var."""
    sections = {m["section"] for m in messages}
    lines = []
    if skim:
        lines.append(f"⚡ {skim} kısa haber")
    if focused:
        lines.append(f"🎯 Odağına uyan {focused} haber")
    if "video" in sections:
        lines.append("🎬 Günün videosu")
    if "try" in sections:
        lines.append("🧪 Bunu dene: küçük bir uygulama görevi")
    if tools:
        lines.append(f"🛠️ {tools} araç sürümü")
    return lines


async def step_compose(ctx: RunContext) -> None:
    messages = build_messages(ctx.conn, ctx.cfg, ctx.bulletin)
    repo_bulletins.replace_messages(ctx.conn, ctx.bulletin.id, messages)
    ctx.stat(messages=len(messages))
