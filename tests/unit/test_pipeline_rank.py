import hashlib
import json
from datetime import timedelta

import pytest

from haberajansi import timeutil
from haberajansi.db import repo_bulletins, repo_misc, repo_stories
from haberajansi.pipeline import cluster, score, tiers
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx, story_of


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def _title(n):
    return hashlib.sha1(f"baslik-{n}".encode()).hexdigest()


def add_story(ctx, n, *, relevance=7, category="arac", tags=(), source="techcrunch-ai", kind="article",
              is_tech=True, hours_ago=2, url=None, **extra):
    """Değerlendirilmiş tek maddelik haber ekler, haber kimliğini döndürür."""
    item = add_item(ctx.conn, source, _title(n), url, kind=kind, hours_ago=hours_ago, **extra)
    cluster.attach_items(ctx)
    story = story_of(ctx.conn, item)
    repo_stories.save_triage(ctx.conn, story, status="ok", is_tech=is_tech, relevance=relevance, category=category,
                             tags=list(tags), title_tr=f"Haber {n}", one_liner_tr="Tek cümle.", actionable=False,
                             fake=False)
    return story


def test_formula_example_from_plan(cfg):
    total, parts = score.combine(cfg.settings.scoring, relevance=8, popularity_value=5, source_weight=1.2,
                                 focus=True, feedback=0.3, freshness_value=1.0)
    assert total == pytest.approx(14.8)                     # w_popularity 0,6 (27 Ekim 2026; önce 0,4 ile 13,8)
    assert parts == {"relevance": 8.0, "popularity": 3.0, "source": 1.0, "focus": 2.0, "feedback": 0.3, "freshness": 0.5}
    clipped, parts = score.combine(cfg.settings.scoring, relevance=0, popularity_value=0, source_weight=1.0,
                                   focus=False, feedback=-9, freshness_value=0)
    assert clipped == -2.0


@pytest.mark.parametrize("signals, expected", [
    ({"sources": 1}, 0.0), ({"sources": 2}, 3.0), ({"sources": 3}, 5.0), ({"sources": 4}, 6.5),
    ({"sources": 5}, 8.0), ({"sources": 9}, 8.0),
    ({"sources": 1, "hn_points": 20}, 0.0), ({"sources": 1, "hn_points": 200}, pytest.approx(5.066, abs=0.01)),
    ({"sources": 1, "hn_points": 100000}, 10.0),
    ({"sources": 1, "reddit_rank": 2}, 6.0), ({"sources": 1, "reddit_rank": 10}, 4.0),
    ({"sources": 1, "reddit_rank": 20}, 2.0),
    ({"sources": 1, "hf_upvotes": 100}, pytest.approx(4.605, abs=0.01)), ({"sources": 1, "hf_upvotes": 9999}, 8.0),
    ({"sources": 3, "hn_points": 200, "reddit_rank": 2}, pytest.approx(7.0)),      # 6 + 0,5 + 0,5
    ({"sources": 5, "hn_points": 100000, "reddit_rank": 1, "hf_upvotes": 500}, 10.0),
])
def test_popularity(signals, expected):
    assert score.popularity(signals) == expected


def test_freshness(cfg):
    scoring = cfg.settings.scoring
    assert [score.freshness(h, scoring) for h in (0, 24, 48, 72, 200)] == [1.0, 1.0, 0.5, 0.0, 0.0]


async def test_score_parts_are_saved_and_focus_adds_exactly_two(ctx, conn):
    url = "https://ornek.dev/rag"
    story = add_story(ctx, 1, relevance=8, tags=["rag"], source="techmeme", url=url)
    add_item(conn, "hackernews", _title(1), url, discussion_url="https://news.ycombinator.com/item?id=1", hn_points=200)
    cluster.attach_items(ctx)
    conn.execute("INSERT INTO tag_weights(tag, weight, updated_at) VALUES('rag', 0.3, ?)", (timeutil.iso(),))
    await tiers.step_rank(ctx)
    before = repo_stories.get(conn, story)
    parts = json.loads(before["score_parts"])
    assert parts["sources"] == 2 and parts["hn_points"] == 200 and parts["source"] == pytest.approx(1.0)
    assert parts["feedback"] == 0.3 and parts["focus"] == 0.0 and parts["freshness"] == 0.5
    assert before["popularity"] == pytest.approx(5.566, abs=0.01)
    assert before["score"] == pytest.approx(sum(v for k, v in parts.items() if k in
                                                ("relevance", "popularity", "source", "focus", "feedback", "freshness")))
    repo_misc.set_setting(conn, "focus_tags", ["rag"])
    await tiers.step_rank(ctx)
    assert repo_stories.get(conn, story)["score"] == pytest.approx(before["score"] + 2.0)


async def test_same_input_same_order(ctx, conn):
    for n in range(12):
        add_story(ctx, n, relevance=7, category=("yazilim", "yapay_zeka", "guvenlik", "is_dunyasi")[n % 4])
    await tiers.step_rank(ctx)
    first = repo_bulletins.entries(conn, ctx.bulletin.id)
    await tiers.step_rank(ctx)
    assert repo_bulletins.entries(conn, ctx.bulletin.id) == first
    assert len(first["must"]) == 3 and len(first["skim"]) == 7 and len(first["rest"]) == 2


async def test_category_cap_and_thresholds(ctx, conn):
    models = [add_story(ctx, n, relevance=10 - n * 0.0, category="yapay_zeka", hours_ago=1 + n) for n in range(4)]
    tool = add_story(ctx, 10, relevance=6, category="yazilim")
    low = add_story(ctx, 11, relevance=5, category="gorus")
    lower = add_story(ctx, 12, relevance=3, category="is_dunyasi")
    await tiers.step_rank(ctx)
    entries = repo_bulletins.entries(conn, ctx.bulletin.id)
    assert len([s for s in entries["must"] if s in models]) == 2          # dört model haberinden yalnızca ikisi
    assert tool in entries["must"] and len(entries["must"]) == 3
    assert set(entries["skim"]) == (set(models) - set(entries["must"])) | {low}   # tavana takılan alt kademeye iner
    assert entries["rest"] == [lower]                                     # eşik altı üst kademeye girmez
    everything = [s for ids in entries.values() for s in ids]
    assert sorted(everything) == sorted([*models, tool, low, lower])      # her aday tam bir bölümde
    assert ctx.bulletin.stats["stories"] == 7 and ctx.bulletin.stats["items_scanned"] == 7
    assert ctx.bulletin.stats["n_must"] == 3


async def test_special_kinds_and_offtopic(ctx, conn):
    video = add_story(ctx, 1, relevance=9, kind="video", source="yt-aiengineer", category="uygulama",
                      url="https://www.youtube.com/watch?v=aaaaaaaaaaa")
    releases = [add_story(ctx, 10 + n, relevance=5, kind="release", source="claude-code-releases", category="arac",
                          hours_ago=1 + n) for n in range(5)]
    big_release = add_story(ctx, 20, relevance=8, kind="release", source="ollama-releases", category="arac")
    off = add_story(ctx, 30, relevance=9, is_tech=False)
    digest = add_item(conn, "tldr-ai", "Sayı", kind="digest")
    cluster.attach_items(ctx)
    await tiers.step_rank(ctx)
    entries = repo_bulletins.entries(conn, ctx.bulletin.id)
    assert entries["must"] == [big_release]                # ilgi puanı 8 olan sürüm üst kademeye aday
    assert entries["tools"] == releases[:3] and set(releases[3:]) <= set(entries["rest"])
    assert video in entries["rest"] and entries["offtopic"] == [off]
    assert entries["digest"] == [story_of(conn, digest)]
    assert "skim" not in entries


async def test_focus_section(ctx, conn):
    repo_misc.set_setting(conn, "focus_tags", ["rag"])
    tagged = [add_story(ctx, n, relevance=3, tags=["rag"], hours_ago=1 + n) for n in range(7)]
    plain = add_story(ctx, 20, relevance=3)
    top = add_story(ctx, 21, relevance=9, tags=["rag"])
    await tiers.step_rank(ctx)
    entries = repo_bulletins.entries(conn, ctx.bulletin.id)
    assert entries["must"] == [top]
    assert entries["focus"] == tagged[:5]                  # en çok 5, üst kademedekiler tekrarlanmaz
    assert set(entries["rest"]) == {*tagged[5:], plain}
    total_with_focus = sum(len(v) for v in entries.values())
    repo_misc.set_setting(conn, "focus_tags", [])
    await tiers.step_rank(ctx)
    assert sum(len(v) for v in repo_bulletins.entries(conn, ctx.bulletin.id).values()) == total_with_focus


async def _next_day(ctx, conn, clock):
    repo_stories.mark_delivered(conn, ctx.bulletin.id)
    conn.execute("UPDATE bulletins SET stage='sent', period_key='onceki-' || id WHERE id=?", (ctx.bulletin.id,))
    clock.advance(hours=24)
    later = make_ctx(conn, ctx.cfg, clock)
    later.bulletin.window_start = timeutil.iso(clock.now() - timedelta(hours=23))
    conn.execute("UPDATE bulletins SET window_start=? WHERE id=?", (later.bulletin.window_start, later.bulletin.id))
    return later


async def test_delivered_story_does_not_come_back(ctx, conn, clock):
    top = add_story(ctx, 1, relevance=9, url="https://ornek.dev/ust")
    rest = add_story(ctx, 2, relevance=2)
    await tiers.step_rank(ctx)
    later = await _next_day(ctx, conn, clock)
    delivered = repo_stories.get(conn, top)
    assert delivered["delivered_tier"] == "must" and delivered["delivered_bulletin_id"] == ctx.bulletin.id
    assert repo_stories.get(conn, rest)["delivered_tier"] == "rest"
    add_item(conn, "theverge-ai", "Aynı habere geç gelen yazı", "https://ornek.dev/ust")      # üstteki habere bağlanır
    cluster.attach_items(later)
    fresh = add_story(later, 3, relevance=7)
    await tiers.step_rank(later)
    entries = repo_bulletins.entries(conn, later.bulletin.id)
    assert entries == {"must": [fresh]}                    # gönderilmiş haber hiçbir bölümde yeniden gelmez


async def test_rerise_works_once(ctx, conn, clock):
    url = "https://ornek.dev/yukselen"
    story = add_story(ctx, 1, relevance=7, source="hackernews", url=url,
                      discussion_url="https://news.ycombinator.com/item?id=5", hn_points=60)
    filler = [add_story(ctx, 10 + n, relevance=9, category=("arac", "model", "uygulama", "sektor", "gorus")[n % 5],
                        hours_ago=1) for n in range(10)]
    await tiers.step_rank(ctx)
    assert story in repo_bulletins.entries(conn, ctx.bulletin.id)["rest"] and filler
    later = await _next_day(ctx, conn, clock)
    assert repo_stories.json_field(repo_stories.get(conn, story), "score_parts")["delivered"] == \
        {"sources": 1, "hn_points": 60}
    # Yeni madde yok, yalnızca puan arttı: 60 → 100 yetmez (150'yi geçmedi).
    conn.execute("UPDATE items SET extra=json_set(extra, '$.hn_points', 100) WHERE story_id=?", (story,))
    await tiers.step_rank(later)
    assert repo_bulletins.entries(conn, later.bulletin.id) == {}
    conn.execute("UPDATE items SET extra=json_set(extra, '$.hn_points', 400) WHERE story_id=?", (story,))
    await tiers.step_rank(later)
    assert repo_bulletins.entries(conn, later.bulletin.id) == {"must": [story]}
    assert tiers.rerisen(repo_stories.get(conn, story))
    third = await _next_day(later, conn, clock)
    risen = repo_stories.get(conn, story)
    assert risen["delivered_tier"] == "must" and risen["repromoted"] == 1
    conn.execute("UPDATE items SET extra=json_set(extra, '$.hn_points', 2000) WHERE story_id=?", (story,))
    await tiers.step_rank(third)
    assert repo_bulletins.entries(conn, third.bulletin.id) == {}


async def test_rerise_by_source_count_and_rest_stays_rest_otherwise(ctx, conn, clock):
    url = "https://ornek.dev/cok-kaynakli"
    story = add_story(ctx, 1, relevance=7, url=url)
    quiet = add_story(ctx, 2, relevance=7, url="https://ornek.dev/sakin")
    filler = [add_story(ctx, 10 + n, relevance=9, category=("arac", "model", "uygulama", "sektor", "gorus")[n % 5],
                        hours_ago=1) for n in range(10)]
    await tiers.step_rank(ctx)
    assert {story, quiet} <= set(repo_bulletins.entries(conn, ctx.bulletin.id)["rest"]) and filler
    later = await _next_day(ctx, conn, clock)
    add_item(conn, "theverge-ai", "x1", url)
    add_item(conn, "simonwillison", "x2", url)
    add_item(conn, "theverge-ai", "y1", "https://ornek.dev/sakin")      # tek kaynak artışı yetmez
    cluster.attach_items(later)
    await tiers.step_rank(later)
    entries = repo_bulletins.entries(conn, later.bulletin.id)
    assert entries == {"must": [story], "rest": [quiet]}
