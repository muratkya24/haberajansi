import json

import pytest

from haberajansi import timeutil
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.pipeline import cluster, fakes
from haberajansi.sources.sync import sync_sources
from haberajansi.text.similarity import is_similar, normalize_title, title_ratio
from tests.helpers import add_item, make_ctx, story_of


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def _stories(conn):
    return conn.execute("SELECT * FROM stories ORDER BY id").fetchall()


def test_similarity():
    a = normalize_title("OpenAI, GPT-6'yı Duyurdu: İşte Yenilikler!")
    assert a == "openai gpt 6 yı duyurdu işte yenilikler"
    assert title_ratio(a, a) == 1.0 and title_ratio(a, "") == 0.0
    assert is_similar(normalize_title("Mistral releases Large 3 with 1M context"),
                      normalize_title("Mistral releases Large 3, with 1M context!"), 0.88)
    assert not is_similar(normalize_title("OpenAI launches GPT-6 for developers"),
                          normalize_title("OpenAI launches Sora 3 video model"), 0.88)


async def test_four_headlines_of_one_announcement_become_one_story(ctx, conn, fake_llm):
    url = "https://openai.com/index/gpt-6"
    a = add_item(conn, "openai-news", "Introducing GPT-6", url)
    b = add_item(conn, "hackernews", "Introducing GPT-6", url + "?utm_source=hn",
                 discussion_url="https://news.ycombinator.com/item?id=1", hn_points=420)
    c = add_item(conn, "techcrunch-ai", "Introducing GPT-6!", "https://techcrunch.com/2026/10/05/gpt-6")
    d = add_item(conn, "simonwillison", "GPT-6 is here and it is fast", "https://simonwillison.net/2026/Oct/5/gpt-6/")
    other = add_item(conn, "theverge-ai", "A robot learned to fold laundry", "https://www.theverge.com/robot")
    created, attached = cluster.attach_items(ctx)
    assert (created, attached) == (3, 2)             # adres ve başlık kademeleri: a+b+c tek haber
    d_story = story_of(conn, d)
    fake_llm.script("cluster", {"groups": [[story_of(conn, a), d_story]]})
    merged = await cluster.model_cluster(ctx)
    assert merged == 1
    assert len({story_of(conn, i) for i in (a, b, c, d)}) == 1 and story_of(conn, other) != story_of(conn, a)
    assert len(_stories(conn)) == 2
    payload = json.loads(fake_llm.calls_for("cluster")[0].variables["basliklar_json"])
    assert {p["id"] for p in payload} == {story_of(conn, a), d_story, story_of(conn, other)}
    assert all("eski" not in p for p in payload)


async def test_two_products_of_same_company_stay_separate(ctx, conn):
    a = add_item(conn, "techcrunch-ai", "OpenAI launches GPT-6 for developers")
    b = add_item(conn, "theverge-ai", "OpenAI launches Sora 3 video model")
    await cluster.step_cluster(ctx)                   # sahte model grup döndürmez
    assert story_of(conn, a) != story_of(conn, b)
    assert ctx.bulletin.stats == {"stories_new": 2, "items_attached": 0, "stories_merged": 0}


async def test_hackernews_post_joins_linked_article_and_official_blog_is_canonical(ctx, conn):
    hn = add_item(conn, "hackernews", "Show HN: yorumlu başlık", "https://www.anthropic.com/news/yeni-model/",
                  discussion_url="https://news.ycombinator.com/item?id=9", hn_points=250, hours_ago=5)
    official = add_item(conn, "anthropic", "Yeni model duyurusu", "https://www.anthropic.com/news/yeni-model",
                        hours_ago=1)
    await cluster.step_cluster(ctx)
    story = repo_stories.get(conn, story_of(conn, hn))
    assert story_of(conn, official) == story["id"]
    assert story["canonical_item_id"] == official and story["title"] == "Yeni model duyurusu"
    items = repo_stories.items_of(conn, story["id"])
    assert [i["source_category"] for i in items] == ["topluluk", "resmi"]


async def test_new_item_joins_story_of_previous_days(ctx, conn, clock):
    old = add_item(conn, "techcrunch-ai", "Mistral releases Large 3 with 1M context")
    await cluster.step_cluster(ctx)
    old_story = story_of(conn, old)
    clock.advance(hours=30)
    later = make_ctx(conn, cfg=ctx.cfg, clock=clock)
    conn.execute("UPDATE bulletins SET period_key='x' WHERE id=?", (ctx.bulletin.id,))
    new = add_item(conn, "theverge-ai", "Mistral releases Large 3, with 1M context!")
    await cluster.step_cluster(later)
    assert story_of(conn, new) == old_story
    assert repo_stories.get(conn, old_story)["last_item_at"] == timeutil.iso(clock.now())
    clock.advance(hours=80)                           # 72 saatlik başlık penceresinin dışı
    late = add_item(conn, "mittr-ai", "Mistral releases Large 3 with 1M context")
    cluster.attach_items(later)
    assert story_of(conn, late) != old_story


async def test_videos_releases_and_digests_are_not_merged_by_title(ctx, conn):
    a = add_item(conn, "claude-code-releases", "Claude Code 2.1.290", kind="release")
    b = add_item(conn, "theverge-ai", "Claude Code 2.1.290")
    v = add_item(conn, "yt-aiengineer", "Claude Code 2.1.290", "https://www.youtube.com/watch?v=abcdefghijk", kind="video")
    d1 = add_item(conn, "therundown", "Sayı 1", "https://www.therundown.ai/p/1", kind="digest")
    d2 = add_item(conn, "tldr-ai", "Sayı 1", "https://www.therundown.ai/p/1", kind="digest")
    hn = add_item(conn, "hackernews", "Bir video", "https://youtu.be/abcdefghijk",
                  discussion_url="https://news.ycombinator.com/item?id=3")
    await cluster.step_cluster(ctx)
    assert len({story_of(conn, i) for i in (a, b, v, d1, d2)}) == 5
    assert story_of(conn, hn) == story_of(conn, v)    # aynı adres yine birleşir
    assert repo_stories.get(conn, story_of(conn, v))["kind"] == "video"
    assert repo_stories.get(conn, story_of(conn, d1))["kind"] == "digest"


def test_valid_groups():
    new, old = {1, 2, 3, 4, 5}, {10, 11}
    assert cluster.valid_groups([[1, 2], [3, 10]], new, old) == [[1, 2], [3, 10]]
    assert cluster.valid_groups([[1, 99]], new, old) == []              # girdide olmayan kimlik
    assert cluster.valid_groups([[1, 2], [2, 3], [4, 5]], new, old) == [[4, 5]]   # iki grupta aynı kimlik
    assert cluster.valid_groups([[1, 10, 11]], new, old) == []          # iki eski başlık
    assert cluster.valid_groups([[1], [2, 2]], new, old) == []          # tek üyeli


async def test_invalid_model_output_is_ignored(ctx, conn, fake_llm):
    a = add_item(conn, "techcrunch-ai", "Birinci konu hakkında haber")
    b = add_item(conn, "theverge-ai", "Tamamen başka bir konu")
    fake_llm.script("cluster", {"groups": [[1, 999]]})
    await cluster.step_cluster(ctx)
    assert story_of(conn, a) != story_of(conn, b)
    cluster_ctx = make_ctx(conn, ctx.cfg, type("C", (), {"now": staticmethod(timeutil.now)})(), dry_run=True)
    for _ in range(2):
        fake_llm.script("cluster", "JSON değil")
    assert await cluster.model_cluster(cluster_ctx) == 0
    for _ in range(3):
        fake_llm.script("cluster", LLMError("yok"))
    assert await cluster.model_cluster(cluster_ctx) == 0
    assert len(_stories(conn)) == 2


async def test_new_story_merges_into_delivered_one(ctx, conn, clock, fake_llm):
    old = add_item(conn, "techcrunch-ai", "Şirket yeni çipini tanıttı")
    await cluster.step_cluster(ctx)
    old_story = story_of(conn, old)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"rest": [old_story]})
    repo_stories.mark_delivered(conn, ctx.bulletin.id)
    conn.execute("INSERT INTO story_state(story_id, read_at) VALUES(?, ?)", (old_story, timeutil.iso()))
    clock.advance(hours=20)
    conn.execute("UPDATE bulletins SET period_key='x' WHERE id=?", (ctx.bulletin.id,))
    later = make_ctx(conn, ctx.cfg, clock)
    conn.execute("UPDATE bulletins SET window_start=? WHERE id=?", (ctx.bulletin.window_end, later.bulletin.id))
    later.bulletin.window_start = ctx.bulletin.window_end
    new = add_item(conn, "theverge-ai", "Yeni çip hakkında bilmeniz gerekenler")
    cluster.attach_items(later)
    new_story = story_of(conn, new)
    assert new_story != old_story
    fake_llm.script("cluster", {"groups": [[new_story, old_story]]})
    assert await cluster.model_cluster(later) == 1
    payload = json.loads(fake_llm.calls_for("cluster")[-1].variables["basliklar_json"])
    assert {"id": old_story, "title": "Şirket yeni çipini tanıttı", "eski": True} in payload
    assert story_of(conn, new) == old_story and repo_stories.get(conn, new_story) is None
    kept = repo_stories.get(conn, old_story)
    assert kept["delivered_tier"] == "rest" and kept["title"] == "Şirket yeni çipini tanıttı"
    assert conn.execute("SELECT COUNT(*) FROM story_state WHERE story_id=?", (old_story,)).fetchone()[0] == 1


async def test_rerun_attaches_nothing_twice(ctx, conn):
    add_item(conn, "techcrunch-ai", "Tek haber")
    await cluster.step_cluster(ctx)
    await cluster.step_cluster(ctx)
    assert len(_stories(conn)) == 1 and ctx.bulletin.stats["stories_new"] == 0


async def test_backfill_items_are_not_clustered(ctx, conn):
    add_item(conn, "techcrunch-ai", "Eski yazı", backfill=True)
    await cluster.step_cluster(ctx)
    assert _stories(conn) == []


async def test_purge_fake_resets_fake_results(ctx, conn):
    issue = add_item(conn, "tldr-ai", "Sayı", kind="digest", digested="fake")
    real = add_item(conn, "techcrunch-ai", "Gerçek haber")
    child = add_item(conn, "tldr-ai", "[sahte] çocuk", "https://ornek.dev/cocuk", fake=True)
    conn.execute("UPDATE items SET via_item_id=? WHERE id=?", (issue, child))
    await cluster.step_cluster(ctx)
    child_story, real_story = story_of(conn, child), story_of(conn, real)
    repo_stories.save_triage(conn, real_story, status="ok", is_tech=True, relevance=7, category="arac", tags=["rag"],
                             title_tr="[sahte] Gerçek haber", one_liner_tr="x", actionable=False, fake=True)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"rest": [child_story, real_story]})
    assert fakes.purge_fake(conn) == {"items": 1, "issues": 1, "stories": 1}
    assert repo_stories.get(conn, child_story) is None
    story = repo_stories.get(conn, real_story)
    assert story["triage_status"] == "pending" and story["title_tr"] is None and story["fake"] == 0
    assert "digested" not in conn.execute("SELECT extra FROM items WHERE id=?", (issue,)).fetchone()[0]
    assert fakes.purge_fake(conn) == {"items": 0, "issues": 0, "stories": 0}


async def test_prereleases_of_one_version_share_a_story(ctx, conn):
    base = "https://github.com/anthropics/claude-code/releases/tag/"
    rc = add_item(conn, "claude-code-releases", "Claude Code 3.0.0-rc3", base + "v3.0.0-rc3", kind="release")
    final = add_item(conn, "claude-code-releases", "Claude Code 3.0.0", base + "v3.0.0", kind="release")
    other = add_item(conn, "claude-code-releases", "Claude Code 3.0.1", base + "v3.0.1", kind="release")
    await cluster.step_cluster(ctx)
    assert story_of(conn, rc) == story_of(conn, final) != story_of(conn, other)
    late = add_item(conn, "claude-code-releases", "Claude Code 3.0.0-rc9", base + "v3.0.0-rc9", kind="release")
    await cluster.step_cluster(ctx)                   # sonraki çalıştırmada da aynı habere bağlanır
    assert story_of(conn, late) == story_of(conn, rc)
