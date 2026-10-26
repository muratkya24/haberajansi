import hashlib
import json

import pytest

from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.pipeline import brief, cluster
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx, story_of


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def add_story(ctx, n, text=None):
    item = add_item(ctx.conn, "techcrunch-ai", hashlib.sha1(f"s{n}".encode()).hexdigest(),
                    text=text, snippet=f"Akış özeti {n}.")
    cluster.attach_items(ctx)
    story = story_of(ctx.conn, item)
    repo_stories.save_triage(ctx.conn, story, status="ok", is_tech=True, relevance=5, category="arac", tags=[],
                             title_tr=f"Eski başlık {n}", one_liner_tr=f"Eski satır {n}.", actionable=False, fake=False)
    return story


def _lines(conn, story):
    row = repo_stories.get(conn, story)
    return row["title_tr"], row["one_liner_tr"]


async def test_single_call_and_lines_are_written(ctx, conn, fake_llm):
    stories = [add_story(ctx, n, text="Yazının uzun metni burada. " * 200 if n == 0 else None) for n in range(7)]
    fake_llm.script("skim_refine", {"items": [
        {"id": stories[0], "title_tr": "Yeni başlık", "one_liner_tr": "Yeni satır."},
        {"id": 9999, "title_tr": "Yabancı", "one_liner_tr": "Girdide olmayan kimlik."},
    ]})
    assert await brief.refine_skim(ctx, stories) == 1
    assert len(fake_llm.calls_for("skim_refine")) == 1
    payload = json.loads(fake_llm.calls[0].variables["haberler_json"])
    assert [p["id"] for p in payload] == stories and payload[1]["title_tr"] == "Eski başlık 1"
    assert len(payload[0]["text"]) <= 1500 and payload[0]["text"].startswith("Yazının uzun metni")
    assert payload[1]["text"].endswith("Akış özeti 1.")          # metni olmayan haberde başlık ve akış özeti
    assert _lines(conn, stories[0]) == ("Yeni başlık", "Yeni satır.")
    assert _lines(conn, stories[1]) == ("Eski başlık 1", "Eski satır 1.")
    assert await brief.refine_skim(ctx, stories) == 0             # bülten başına bir kez
    assert len(fake_llm.calls_for("skim_refine")) == 1


async def test_disabled_makes_no_call(ctx, conn, fake_llm):
    stories = [add_story(ctx, n) for n in range(2)]
    ctx.cfg.settings.bulletin.refine_skim = False
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"skim": stories})
    await brief.step_enrich(ctx)
    assert fake_llm.calls == [] and ctx.bulletin.stats["skim_changed"] == 0
    assert ctx.bulletin.stats["deep_read"] == {}                  # iyileştirme kapalıyken sayfalar da çekilmez


async def test_error_keeps_old_lines(ctx, conn, fake_llm):
    stories = [add_story(ctx, n) for n in range(2)]
    for _ in range(3):
        fake_llm.script("skim_refine", LLMError("sunucu hatası"))
    assert await brief.refine_skim(ctx, stories) == 0
    assert _lines(conn, stories[0]) == ("Eski başlık 0", "Eski satır 0.")
    assert "skim_refined" not in ctx.bulletin.stats


async def test_enrich_reads_pages_then_refines(ctx, conn, fake_llm):
    stories = [add_story(ctx, n) for n in range(3)]
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"skim": stories})
    await brief.step_enrich(ctx)
    assert ctx.bulletin.stats["deep_read"] == {"failed": 3}       # sahte HTTP 404 döndürür, hat sürer
    assert ctx.bulletin.stats["skim_changed"] == 3 and ctx.bulletin.stats["briefs"] == 0
    assert _lines(conn, stories[0]) == ("Eski başlık 0", "Eski satır 0.")     # sahte model satırları aynen bırakır
    assert await brief.refine_skim(ctx, []) == 0
