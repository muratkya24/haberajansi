import pytest

from haberajansi.bot import callbacks
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_misc, repo_sources, repo_state, repo_stories
from haberajansi.personalization import feedback
from haberajansi.pipeline import cluster, score, tiers
from haberajansi.scheduler import jobs
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx, story_of


@pytest.fixture
def run_ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def _story(run_ctx, title, tags, source="simonwillison"):
    item = add_item(run_ctx.conn, source, title)
    cluster.attach_items(run_ctx)
    story = story_of(run_ctx.conn, item)
    repo_stories.save_triage(run_ctx.conn, story, status="ok", is_tech=True, relevance=7, category="arac",
                             tags=tags, title_tr=title, one_liner_tr="satır", actionable=False, fake=False)
    return story


def _adj(conn, key="simonwillison"):
    return repo_sources.get_by_key(conn, key).feedback_adj


async def test_votes_move_tag_and_source_weights(run_ctx, conn, cfg, messenger):
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    story = _story(run_ctx, "İki etiketli haber", ["rag", "ajanlar"])
    await callbacks.handle(ctx, f"v:{story}:1", "cb", None)
    assert score.tag_weights(conn) == {"rag": 0.3, "ajanlar": 0.3} and _adj(conn) == 0.1
    await callbacks.handle(ctx, f"v:{story}:-1", "cb", None)       # önce eski etki geri alınır, sonra olumsuz işlenir
    assert score.tag_weights(conn) == {"rag": -0.3, "ajanlar": -0.3} and _adj(conn) == -0.1
    await callbacks.handle(ctx, f"v:{story}:-1", "cb", None)       # aynı oya ikinci basış sıfırlar
    assert score.tag_weights(conn) == {"rag": 0.0, "ajanlar": 0.0} and _adj(conn) == 0.0
    assert repo_state.votes(conn, [story]) == {}


def test_weights_stay_within_limits(run_ctx, conn, cfg):
    stories = [_story(run_ctx, f"Haber {n}", ["rag"]) for n in range(8)]
    for story in stories:
        feedback.apply_vote(conn, cfg, story, 0, 1)
    assert score.tag_weights(conn) == {"rag": 1.5} and _adj(conn) == 0.5
    for story in stories:
        feedback.apply_vote(conn, cfg, story, 1, -1)
    assert score.tag_weights(conn) == {"rag": -1.5} and _adj(conn) == -0.5


def decayed(conn, cfg):
    """Bakım turunun sönümle ilgili sonucu (aynı tur günlük yedeği de alır)."""
    return [name for name in jobs.run_maintenance(conn, cfg) if name == "decay"]


def test_decay_runs_once_a_week(run_ctx, conn, cfg, clock):
    story = _story(run_ctx, "Haber", ["rag"])
    feedback.apply_vote(conn, cfg, story, 0, 1)
    assert decayed(conn, cfg) == []                                # ilk çalıştırma: yalnızca hafta kaydedilir
    assert repo_misc.get_setting(conn, feedback.DECAY_KEY) == "2026-W41"
    clock.advance(days=3)
    assert decayed(conn, cfg) == [] and score.tag_weights(conn) == {"rag": 0.3}
    clock.advance(days=4)                                          # yeni hafta
    assert decayed(conn, cfg) == ["decay"]
    assert score.tag_weights(conn) == {"rag": 0.285} and _adj(conn) == 0.095
    assert decayed(conn, cfg) == [] and score.tag_weights(conn) == {"rag": 0.285}
    clock.advance(days=21)                                         # üç hafta kapalı kaldı: tek sönüm
    assert decayed(conn, cfg) == ["decay"]
    assert score.tag_weights(conn) == {"rag": pytest.approx(0.2708, abs=1e-4)}


async def test_downvoted_story_and_source_stay_listed(run_ctx, conn, cfg):
    liked = _story(run_ctx, "Beğenilen", ["rag"], source="techcrunch-ai")
    disliked = _story(run_ctx, "Beğenilmeyen", ["sektor"])
    later = _story(run_ctx, "Aynı etiketli yeni haber", ["sektor"])
    await tiers.step_rank(run_ctx)
    before = repo_stories.get(conn, later)["score"]
    feedback.apply_vote(conn, cfg, disliked, 0, -1)
    feedback.apply_vote(conn, cfg, liked, 0, 1)
    await tiers.step_rank(run_ctx)
    entries = repo_bulletins.entries(conn, run_ctx.bulletin.id)
    assert sorted(s for ids in entries.values() for s in ids) == sorted([liked, disliked, later])
    # Etiket −0,3 ve kaynak −0,1: aynı etiketli, aynı kaynaklı haber 0,4 puan geriler ama listede kalır.
    assert repo_stories.get(conn, later)["score"] == pytest.approx(before - 0.4)
    assert repo_sources.get_by_key(conn, "simonwillison").status == "active"
