import pytest

from haberajansi.bot import render
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.pipeline import cluster, compose, tiers
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx, story_of


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def add_release(ctx, title, *, relevance=5, source="claude-code-releases", hours_ago=2.0):
    item = add_item(ctx.conn, source, title, kind="release", hours_ago=hours_ago)
    cluster.attach_items(ctx)
    story = story_of(ctx.conn, item)
    repo_stories.save_triage(ctx.conn, story, status="ok", is_tech=True, relevance=relevance, category="arac", tags=[],
                             title_tr=f"{title} sürümü yayınlandı", one_liner_tr=f"{title} içinde hata düzeltmeleri var.",
                             actionable=False, fake=False)
    return story


async def test_five_releases_three_in_section_two_in_full_list(ctx, conn, cfg):
    releases = [add_release(ctx, f"Claude Code 2.1.{290 + n}", hours_ago=1 + n) for n in range(5)]
    await tiers.step_rank(ctx)
    sections = repo_bulletins.entries(conn, ctx.bulletin.id)
    assert sections["tools"] == releases[:3] and sections["rest"] == releases[3:]
    messages = {m["section"]: m for m in compose.build_messages(conn, cfg, ctx.bulletin)}
    body = messages["tools"]["body"]
    assert body.startswith("🛠️ <b>ARAÇLAR</b>\n\n") and body.count("🔹") == 3 and messages["tools"]["keyboard"] is None
    # Satır: sürümün kendi adı ve ne değiştiğinin tek cümlesi.
    assert ">Claude Code 2.1.290</a></b>\nClaude Code 2.1.290 içinde hata düzeltmeleri var." in body
    assert "sürümü yayınlandı" not in body
    rest = compose.story_views(conn, compose.remaining_ids(sections))
    assert [v.id for v in rest] == releases[3:] and compose.grouped(rest)[0][0] == "🤖 Yapay zekâ"
    assert messages["closing"]["body"] == "📚 <b>Dahası var</b>\nGeri kalan 2 haber aşağıda."
    listing = render.list_message("all", 2, compose.grouped(rest), 1, 1)
    assert listing.count("•") == 2 and "2.1.293" in listing and "2.1.294" in listing
    assert sum(len(v) for v in sections.values()) == 5              # hiçbir sürüm kaybolmaz


async def test_release_with_relevance_eight_is_top_tier_candidate(ctx, conn, cfg):
    big = add_release(ctx, "Ollama 0.15.0", relevance=8, source="ollama-releases")
    small = add_release(ctx, "Ollama 0.14.3", relevance=7, source="ollama-releases")
    await tiers.step_rank(ctx)
    sections = repo_bulletins.entries(conn, ctx.bulletin.id)
    assert sections == {"must": [big], "tools": [small]}
    sections_shown = [m["section"] for m in compose.build_messages(conn, cfg, ctx.bulletin)]
    assert sections_shown == ["header", "must", "tools"]


async def test_release_from_non_tool_source_is_not_in_tools(ctx, conn):
    other = add_release(ctx, "Blogdaki sürüm yazısı", source="simonwillison")
    await tiers.step_rank(ctx)
    assert repo_bulletins.entries(conn, ctx.bulletin.id) == {"rest": [other]}
