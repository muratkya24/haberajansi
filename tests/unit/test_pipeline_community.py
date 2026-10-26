import hashlib
import json

import httpx
import pytest

from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.pipeline import brief, cluster, community, compose
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_bytes
from tests.helpers import add_item, make_ctx, story_of

HN_URL = "https://news.ycombinator.com/item?id=49957068"
REDDIT_URL = "https://www.reddit.com/r/LocalLLaMA/comments/1wyefkt/baslik/"
FULL = "Tam metin cümlesi burada duruyor. " * 60


@pytest.fixture
def web(conn, cfg, clock, fake_llm):
    """Sahte HTTP: istekler kaydedilir; yanıtlar kayıtlı Hacker News ağacı ve Reddit yorum akışı."""
    sync_sources(conn, cfg.sources)
    requests: list[str] = []
    bodies = {"hn": fixture_bytes("hn_item.json"), "reddit": fixture_bytes("reddit_comments.xml")}

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if request.url.host == "hn.algolia.com":
            return httpx.Response(200, content=bodies["hn"])
        if request.url.host == "www.reddit.com":
            return httpx.Response(200, content=bodies["reddit"])
        return httpx.Response(404)

    ctx = make_ctx(conn, cfg, clock, handler=handler)
    ctx.requests, ctx.bodies = requests, bodies
    return ctx


def _story(ctx, n, *, hn=False, reddit=False):
    url = f"https://ornek.dev/haber-{n}"
    title = hashlib.sha1(f"baslik-{n}".encode()).hexdigest()       # başlık benzerliği haberleri birleştirmesin
    add_item(ctx.conn, "simonwillison", title, url, text=FULL)
    if hn:
        add_item(ctx.conn, "hackernews", title, url, kind="post", discussion_url=HN_URL,
                 hn_id=49957068, hn_points=502)
    if reddit:
        add_item(ctx.conn, "reddit-localllama", title, url, kind="post",
                 discussion_url=REDDIT_URL.replace("1wyefkt", f"1wyefk{n}"), reddit_rank=2)
    cluster.attach_items(ctx)
    story = story_of(ctx.conn, ctx.conn.execute("SELECT id FROM items WHERE url=? ORDER BY id", (url,)).fetchone()[0])
    repo_stories.save_triage(ctx.conn, story, status="ok", is_tech=True, relevance=8, category="arac", tags=[],
                             title_tr=f"Haber {n}", one_liner_tr="Tek cümle.", actionable=False, fake=False)
    return story


def _community(conn, story):
    return json.loads(repo_stories.get(conn, story)["community"] or "null")


def test_parsers_on_recorded_responses(cfg):
    count, text = community.parse_hn(json.loads(fixture_bytes("hn_item.json")), top=30, max_chars=12000)
    assert count == 78 and len(text) <= 12000 and 5 < len(text.splitlines()) <= 30
    assert all(line.startswith("- ") and "<p>" not in line and "<a " not in line for line in text.splitlines())
    count, text = community.parse_reddit(fixture_bytes("reddit_comments.xml"), max_chars=12000)
    assert count == 146 and len(text) <= 12000 and text.startswith("- ")      # gönderinin kendisi sayılmaz
    assert "/u/" not in text.splitlines()[0].split(":")[0]


async def test_must_story_with_discussion_gets_line(web, conn, cfg, fake_llm):
    with_hn, without = _story(web, 1, hn=True), _story(web, 2)
    repo_bulletins.replace_entries(conn, web.bulletin.id, {"must": [with_hn, without]})
    await brief.step_enrich(web)
    saved = _community(conn, with_hn)
    assert saved["platform"] == "Hacker News" and saved["count"] == 78 and saved["text"].startswith("[sahte]")
    assert _community(conn, without) is None and web.bulletin.stats["community"] == 1
    call = fake_llm.calls_for("community")[0]
    assert call.variables["platform"] == "Hacker News" and call.variables["yorumlar"].startswith("- ")
    assert "<icerik>" in call.request.user
    messages = {m["ref_id"]: m for m in compose.build_messages(conn, cfg, web.bulletin) if m["section"] == "must"}
    assert f"<i>(Hacker News, {saved['count']} yorum)</i>" in messages[with_hn]["body"]
    assert "<b>Topluluk</b>" in messages[with_hn]["body"] and "Topluluk" not in messages[without]["body"]
    assert HN_URL in messages[with_hn]["keyboard"]
    # İkinci çalıştırma: yorumlar yeniden çekilmez, model yeniden çağrılmaz.
    before = list(web.requests)
    await community.summarize(web, [with_hn, without])
    assert web.requests == before and len(fake_llm.calls_for("community")) == 1
    row = conn.execute("SELECT platform, comment_count FROM discussions WHERE story_id=?", (with_hn,)).fetchone()
    assert tuple(row) == ("hn", saved["count"])


async def test_four_comments_do_not_call_model(web, conn, fake_llm):
    tree = {"id": 1, "children": [{"author": f"k{n}", "text": f"<p>Yorum {n}</p>", "children": []} for n in range(3)]}
    tree["children"][0]["children"] = [{"author": "y", "text": "Yanıt", "children": []}]
    web.bodies["hn"] = json.dumps(tree).encode()
    story = _story(web, 1, hn=True)
    assert await community.summarize(web, [story]) == 0
    assert fake_llm.calls_for("community") == []
    assert _community(conn, story)["count"] == 4 and _community(conn, story)["text"] is None


async def test_at_most_one_reddit_discussion_per_bulletin(web, conn, fake_llm):
    stories = [_story(web, n, reddit=True) for n in (1, 2)]
    assert await community.summarize(web, stories) == 1
    reddit_requests = [u for u in web.requests if "reddit.com" in u]
    assert len(reddit_requests) == 1 and reddit_requests[0].endswith("/.rss")
    assert _community(conn, stories[0])["platform"] == "Reddit" and _community(conn, stories[1]) is None
    await community.summarize(web, stories)                       # yeniden çalıştırma sınırı aşmaz
    assert len([u for u in web.requests if "reddit.com" in u]) == 1


async def test_hacker_news_is_preferred_over_reddit(web, conn):
    story = _story(web, 1, hn=True, reddit=True)
    await community.summarize(web, [story])
    assert _community(conn, story)["platform"] == "Hacker News"
    assert not [u for u in web.requests if "reddit.com" in u]


async def test_insufficient_tone_gives_no_line(web, conn, cfg, fake_llm):
    story = _story(web, 1, hn=True)
    repo_bulletins.replace_entries(conn, web.bulletin.id, {"must": [story]})
    fake_llm.script("community", {"ton": "yetersiz", "topluluk": None})
    await brief.step_enrich(web)
    assert _community(conn, story)["text"] is None and _community(conn, story)["tone"] == "yetersiz"
    body = compose.build_messages(conn, cfg, web.bulletin)[1]["body"]
    assert "Topluluk" not in body and "<b>Neden önemli:</b>" in body


async def test_model_or_fetch_failure_only_drops_the_line(web, conn, cfg, fake_llm):
    first, second = _story(web, 1, hn=True), _story(web, 2, hn=True)
    repo_bulletins.replace_entries(conn, web.bulletin.id, {"must": [first, second]})
    for _ in range(3):                                            # asıl rol ve iki yedeği
        fake_llm.script("community", LLMError("yanıt yok"))
    await brief.step_enrich(web)
    assert _community(conn, first) is None and _community(conn, second)["text"]   # biri düşer, diğeri yazılır
    assert repo_stories.get(conn, first)["brief_status"] == "ok"
    web.bodies["hn"] = b"bozuk"
    third = _story(web, 3, hn=True)
    conn.execute("DELETE FROM discussions")
    assert await community.summarize(web, [third]) == 0 and _community(conn, third) is None
