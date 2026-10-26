import hashlib
import json

import pytest

from haberajansi.db import repo_misc, repo_stories
from haberajansi.llm.base import BudgetExceeded, LLMError
from haberajansi.pipeline import cluster, triage
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx, story_of


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


async def _seed(ctx, count):
    # Başlıklar birbirine benzemesin ki başlık kademesi birleştirmesin.
    ids = [add_item(ctx.conn, "techcrunch-ai", hashlib.sha1(str(n).encode()).hexdigest(), snippet=f"Özet {n}")
           for n in range(count)]
    cluster.attach_items(ctx)
    return [story_of(ctx.conn, i) for i in ids]


def _item(story_id, **changes):
    return {"id": story_id, "is_tech": True, "relevance": 8, "category": "arac", "tags": ["rag", "uydurma-etiket"],
            "new_tag": None, "title_tr": f"Başlık {story_id}", "one_liner_tr": "Tek cümle.", "actionable": True,
            **changes}


async def test_45_stories_make_three_calls(ctx, conn, fake_llm):
    stories = await _seed(ctx, 45)
    assert len(set(stories)) == 45
    await triage.step_triage(ctx)
    calls = fake_llm.calls_for("triage")
    assert [len(json.loads(c.variables["adaylar_json"])) for c in calls] == [20, 20, 5]
    assert ctx.bulletin.stats["triaged"] == 45 and ctx.bulletin.stats["triage_failed"] == 0
    story = repo_stories.get(conn, stories[0])
    assert story["triage_status"] == "ok" and story["title_tr"].startswith("[sahte] ") and story["fake"] == 1
    first = json.loads(calls[0].variables["adaylar_json"])[0]
    assert first == {"id": stories[0], "title": story["title"], "sources": ["TechCrunch"], "kind": "article",
                     "snippet": "Özet 0", "signals": {}}
    assert "- rag: retrieval" in calls[0].variables["etiket_sozlugu"]
    assert "MacBook Air M4" in calls[0].variables["profil"]


async def test_missing_ids_trigger_one_extra_call(ctx, conn, fake_llm):
    stories = await _seed(ctx, 5)
    fake_llm.script("triage", {"items": [_item(s) for s in stories[:3]]})
    fake_llm.script("triage", {"items": [_item(stories[3], relevance=2)]})     # biri yine eksik
    await triage.step_triage(ctx)
    calls = fake_llm.calls_for("triage")
    assert len(calls) == 2
    assert [c["id"] for c in json.loads(calls[1].variables["adaylar_json"])] == stories[3:]
    assert repo_stories.get(conn, stories[3])["relevance"] == 2
    last = repo_stories.get(conn, stories[4])
    assert (last["triage_status"], last["relevance"], last["category"]) == ("failed", 3, "diger")
    assert ctx.bulletin.stats["triaged"] == 4 and "model_unavailable" not in ctx.bulletin.stats


async def test_unknown_tags_dropped_and_suggestion_recorded(ctx, conn, fake_llm):
    (story,) = await _seed(ctx, 1)
    repo_misc.set_setting(conn, "profile_text", "Benim profilim")
    fake_llm.script("triage", {"items": [_item(story, new_tag="Robotik"), _item(9999)]})
    await triage.step_triage(ctx)
    saved = repo_stories.get(conn, story)
    assert repo_stories.tags_of(saved) == ["rag"] and saved["actionable"] == 1 and saved["is_tech"] == 1
    event = conn.execute("SELECT * FROM events WHERE type='tag_suggestion'").fetchone()
    assert json.loads(event["data"]) == {"tag": "robotik"} and event["ref_id"] == story
    assert fake_llm.calls[0].variables["profil"] == "Benim profilim"


async def test_error_gives_safe_defaults(ctx, conn, fake_llm):
    stories = await _seed(ctx, 25)
    for _ in range(3):
        fake_llm.script("triage", LLMError("sunucu hatası"))     # ilk grup: rol ve iki yedeği düşer
    await triage.step_triage(ctx)
    failed = repo_stories.get(conn, stories[0])
    assert (failed["triage_status"], failed["relevance"], failed["category"], failed["title_tr"]) == \
        ("failed", 3, "diger", failed["title"])
    assert failed["is_tech"] == 1 and failed["fake"] == 0
    assert repo_stories.get(conn, stories[24])["triage_status"] == "ok"     # ikinci grup yine denenir
    assert ctx.bulletin.stats["triage_failed"] == 20


async def test_budget_error_stops_calling_and_marks_model_unavailable(ctx, conn, fake_llm):
    await _seed(ctx, 45)
    fake_llm.script("triage", BudgetExceeded("günlük istek sınırı doldu (250/250)"))
    await triage.step_triage(ctx)
    assert len(fake_llm.calls_for("triage")) == 1
    assert ctx.bulletin.stats["triage_failed"] == 45
    assert "günlük istek sınırı" in ctx.bulletin.stats["model_unavailable"]


async def test_triaged_story_is_not_triaged_again_and_digests_skipped(ctx, conn, fake_llm):
    await _seed(ctx, 3)
    add_item(conn, "tldr-ai", "Bülten sayısı", kind="digest")
    cluster.attach_items(ctx)
    await triage.step_triage(ctx)
    assert len(fake_llm.calls_for("triage")) == 1
    assert len(json.loads(fake_llm.calls[0].variables["adaylar_json"])) == 3
    await triage.step_triage(ctx)
    assert len(fake_llm.calls_for("triage")) == 1


async def test_candidate_signals(ctx, conn):
    url = "https://ornek.dev/yazi"
    a = add_item(conn, "hackernews", "Bir yazı", url, discussion_url="https://news.ycombinator.com/item?id=1",
                 hn_points=310, hn_comments=80)
    add_item(conn, "reddit-localllama", "Bir yazı", url, discussion_url="https://www.reddit.com/r/x/1", reddit_rank=4)
    add_item(conn, "simonwillison", "Bir yazı üzerine notlar", url, snippet="Blog özeti")
    cluster.attach_items(ctx)
    story = repo_stories.get(conn, story_of(conn, a))
    record = triage.candidate(story, repo_stories.items_of(conn, story["id"]))
    assert record["signals"] == {"hn_points": 310, "reddit_rank": 4}
    assert record["sources"] == ["Hacker News", "r/LocalLLaMA", "Simon Willison"]
    assert record["snippet"] == "Blog özeti" and record["title"] == "Bir yazı üzerine notlar"
