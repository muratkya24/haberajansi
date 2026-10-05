import hashlib
import json

import pytest

from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm.base import BudgetExceeded, LLMError
from haberajansi.pipeline import brief, cluster
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx, story_of

FULL = "Tam metin cümlesi burada duruyor. " * 60          # 1.200 karakterden uzun
GOOD = {"ne_cikti": "Model çıktı.", "neden_onemli": "İşine yarar.", "dikkat": None, "terimler": [], "guven": "tam"}


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def add_story(ctx, n, *, text=FULL, status=None, snippet="Akış özeti.", source="techcrunch-ai", url=None):
    item = add_item(ctx.conn, source, hashlib.sha1(f"b{n}".encode()).hexdigest(), url, text=text, snippet=snippet)
    if status:
        ctx.conn.execute("UPDATE items SET content_status=?, content_text=? WHERE id=?", (status, text, item))
    cluster.attach_items(ctx)
    story = story_of(ctx.conn, item)
    repo_stories.save_triage(ctx.conn, story, status="ok", is_ai=True, relevance=8, category="arac", tags=[],
                             title_tr=f"Haber {n}", one_liner_tr=f"Tek cümle {n}.", actionable=False, fake=False)
    return story


def _brief(conn, story):
    row = repo_stories.get(conn, story)
    return row["brief_status"], json.loads(row["brief"]) if row["brief"] else None


async def test_three_must_stories_make_three_calls(ctx, conn, fake_llm):
    stories = [add_story(ctx, n) for n in range(3)]
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": stories})
    await brief.step_enrich(ctx)
    calls = fake_llm.calls_for("brief")
    assert len(calls) == 3 and ctx.bulletin.stats["briefs"] == 3 and ctx.bulletin.stats["briefs_failed"] == 0
    status, data = _brief(conn, stories[0])
    assert status == "ok" and data["ne_cikti"].startswith("[sahte]") and data["neden_onemli"]
    assert data["guven"] == "tam" and data["content_status"] == "ok" and data["minutes"] >= 1
    variables = calls[0].variables
    assert variables["metin_durumu"] == "tam metin" and variables["metin"] == FULL
    assert variables["kaynak"] == "TechCrunch AI" and variables["diger_basliklar"] == "-"
    assert repo_stories.get(conn, stories[0])["fake"] == 1
    await brief.step_enrich(ctx)                       # yazılmış özet yeniden istenmez
    assert len(fake_llm.calls_for("brief")) == 3


async def test_status_sentence_and_lowered_confidence(ctx, conn, fake_llm):
    partial = add_story(ctx, 1, text="Kısa metin. " * 30, status="partial")
    cut = add_story(ctx, 2, text="Çok uzun metin cümlesi burada. " * 1500)
    headline = add_story(ctx, 3, text=None, status="failed")
    for _ in range(3):
        fake_llm.script("brief", GOOD)                 # model her seferinde "tam" der
    await brief.write_briefs(ctx, [partial, cut, headline])
    by_story = {c.variables["baslik"]: c.variables for c in fake_llm.calls_for("brief")}
    titles = {s: repo_stories.get(conn, s)["title"] for s in (partial, cut, headline)}
    assert by_story[titles[partial]]["metin_durumu"] == "metnin ilk bölümü (kesildi)"
    assert by_story[titles[cut]]["metin_durumu"] == "metnin ilk bölümü (kesildi)"
    assert len(by_story[titles[cut]]["metin"]) <= 24000
    assert by_story[titles[headline]]["metin_durumu"] == "yalnızca başlık ve kısa özet"
    assert by_story[titles[headline]]["metin"] == f"{titles[headline]}\n\nAkış özeti."
    assert [_brief(conn, s)[1]["guven"] for s in (partial, cut, headline)] == ["kismi", "kismi", "baslik"]
    assert _brief(conn, headline)[1]["minutes"] is None


async def test_model_cannot_raise_confidence_but_can_lower_it(ctx, conn, fake_llm):
    story = add_story(ctx, 1)
    fake_llm.script("brief", {**GOOD, "guven": "kismi"})
    await brief.write_briefs(ctx, [story])
    assert _brief(conn, story)[1]["guven"] == "kismi"
    assert brief.lower_confidence("tam", "baslik") == "baslik" and brief.code_confidence("none", False) == "baslik"


async def test_other_source_titles_enter_prompt(ctx, conn, fake_llm):
    url = "https://ornek.dev/ortak"
    story = add_story(ctx, 1, source="anthropic", url=url)
    add_item(conn, "hackernews", "Tartışma başlığı", url, discussion_url="https://news.ycombinator.com/item?id=4")
    cluster.attach_items(ctx)
    await brief.write_briefs(ctx, [story])
    variables = fake_llm.calls_for("brief")[0].variables
    assert variables["kaynak"] == "Anthropic" and variables["diger_basliklar"] == "- Tartışma başlığı (Hacker News)"


async def test_hype_answer_is_rewritten_once(ctx, conn, fake_llm):
    story = add_story(ctx, 1)
    fake_llm.script("brief", {**GOOD, "ne_cikti": "Çığır açan bir model çıktı."})
    fake_llm.script("brief", GOOD)
    await brief.write_briefs(ctx, [story])
    assert len(fake_llm.calls_for("brief")) == 2 and _brief(conn, story)[1]["ne_cikti"] == "Model çıktı."


async def test_error_marks_brief_failed_and_others_continue(ctx, conn, fake_llm):
    first, second, third = (add_story(ctx, n) for n in range(3))
    for _ in range(3):
        fake_llm.script("brief", LLMError("sunucu hatası"))      # rol ve iki yedeği
    assert await brief.write_briefs(ctx, [first, second]) == (1, 1)
    assert _brief(conn, first) == ("failed", None) and _brief(conn, second)[0] == "ok"
    fake_llm.script("brief", BudgetExceeded("kota doldu"))
    conn.execute("UPDATE stories SET brief_status='none' WHERE id=?", (first,))
    assert await brief.write_briefs(ctx, [first, third]) == (0, 2)       # kota dolunca kalanlar çağrılmaz
    assert _brief(conn, third) == ("failed", None)
    assert len(fake_llm.calls_for("brief")) == 5


async def test_enrich_is_skipped_for_raw_bulletin(ctx, conn, fake_llm):
    story = add_story(ctx, 1)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": [story], "skim": [add_story(ctx, 2)]})
    ctx.stat(model_unavailable="kota doldu")
    await brief.step_enrich(ctx)
    assert fake_llm.calls == [] and _brief(conn, story) == ("none", None)
