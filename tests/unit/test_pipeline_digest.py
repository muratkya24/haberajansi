from datetime import timedelta

import httpx
import pytest

from haberajansi import timeutil
from haberajansi.db import repo_bulletins, repo_items, repo_sources
from haberajansi.llm.base import LLMError
from haberajansi.pipeline import digest
from haberajansi.pipeline.run import RunContext
from haberajansi.sources.base import RawItem
from haberajansi.sources.http import HttpClient
from haberajansi.sources.sync import sync_sources
from haberajansi.text import extract
from tests.conftest import fixture_bytes

ISSUE_URL = "https://tldr.tech/ai/2026-10-05"
KOLIBRI = "https://www.testingcatalog.com/aleph-alpha-releases-open-weight-kolibri-with-1m-context/?utm_source=tldrai"
CNBC_PREFIX = "https://www.cnbc.com/2026/10/02/anthropic-to-invest-100-million"


@pytest.fixture
async def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    source = repo_sources.get_by_key(conn, "tldr-ai")
    repo_items.insert_items(conn, source, [RawItem(
        external_id="tldr-1", kind="digest", url=ISSUE_URL, title="TLDR AI 2026-10-05",
        published_at=clock.now() - timedelta(hours=2), snippet="günün sayısı")], partial_chars=1200)
    bulletin = repo_bulletins.create(conn, kind="daily", period_key="2026-10-05", dry_run=False,
                                     window_start=timeutil.iso(clock.now() - timedelta(hours=48)),
                                     window_end=timeutil.iso(clock.now()))
    state = {"fail": False, "requests": []}

    def handler(request):
        state["requests"].append(str(request.url))
        if state["fail"]:
            return httpx.Response(503)
        return httpx.Response(200, content=fixture_bytes("digest_tldr-ai.html"))

    async with HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler)) as http:
        context = RunContext(conn=conn, cfg=cfg, bulletin=bulletin, dry_run=False, messenger=None, http=http)
        context.extras["state"] = state
        yield context


def _children(conn):
    return conn.execute("SELECT * FROM items WHERE via_item_id IS NOT NULL ORDER BY id").fetchall()


async def test_only_listed_links_are_written(ctx, fake_llm, clock):
    conn = ctx.conn
    clock.advance(minutes=3)
    fake_llm.script("digest_extract", {"items": [
        {"title": "Aleph Alpha Kolibri", "url": KOLIBRI.split("?")[0], "summary": "Açık ağırlıklı model."},
        {"title": "Uydurma haber", "url": "https://uydurma.example.com/haber", "summary": "Listede yok."},
        {"title": "Anthropic yatırımı", "url": "PLACEHOLDER", "summary": "Eğitim yatırımı."},
    ]})
    # Üçüncü adres izleme parametreleriyle birlikte sayfadaki listeden alınır.
    html = fixture_bytes("digest_tldr-ai.html").decode()
    cnbc = next(url for url, _ in extract.extract_with_links(html, ISSUE_URL)[1] if url.startswith(CNBC_PREFIX))
    fake_llm._scripts["digest_extract"][0]["items"][2]["url"] = cnbc
    await digest.step_digest(ctx)
    children = _children(conn)
    assert [c["title"] for c in children] == ["Aleph Alpha Kolibri", "Anthropic yatırımı"]
    issue = conn.execute("SELECT * FROM items WHERE kind='digest'").fetchone()
    assert all(c["via_item_id"] == issue["id"] and c["kind"] == "article" and c["source_id"] == issue["source_id"]
               and not c["is_backfill"] for c in children)
    assert children[0]["url"] == KOLIBRI and children[0]["snippet"] == "Açık ağırlıklı model."
    assert children[0]["url_canonical"] == "https://testingcatalog.com/aleph-alpha-releases-open-weight-kolibri-with-1m-context"
    assert repo_items.extra_of(issue)["digested"] == "fake" and repo_items.extra_of(children[0])["fake"] is True
    assert ctx.bulletin.stats == {"digest_issues": 1, "digest_items": 2}
    assert ctx.bulletin.window_end == timeutil.iso(clock.now())
    variables = fake_llm.calls_for("digest_extract")[0].variables
    assert variables["bulten_adi"] == "TLDR AI" and variables["en_cok"] == 12
    assert "| " + KOLIBRI in variables["baglantilar"] and "Kolibri" in variables["metin"]


async def test_links_are_recorded_as_mentions(ctx):
    await digest.step_digest(ctx)
    rows = ctx.conn.execute("SELECT site_key, signal, strength FROM link_mentions").fetchall()
    sites = {r["site_key"] for r in rows}
    assert {"testingcatalog.com", "epoch.ai"} <= sites
    assert "cnbc.com" not in sites                     # CNBC artık takip edilen kaynak: anması aday sayılmaz
    assert all(r["signal"] == "newsletter" and r["strength"] == 0.5 for r in rows)


async def test_model_error_keeps_issue_and_pipeline_continues(ctx, fake_llm):
    fake_llm.script("digest_extract", LLMError("sunucu hatası"))
    for _ in range(2):                       # hızlı ve yedek rol de düşer
        fake_llm.script("digest_extract", LLMError("sunucu hatası"))
    await digest.step_digest(ctx)
    assert _children(ctx.conn) == []
    issue = ctx.conn.execute("SELECT * FROM items WHERE kind='digest'").fetchone()
    assert repo_items.extra_of(issue)["digested"] == "failed"
    assert ctx.bulletin.stats["digest_items"] == 0


async def test_page_fetch_failure_keeps_issue(ctx, fake_llm):
    ctx.extras["state"]["fail"] = True
    await digest.step_digest(ctx)
    assert _children(ctx.conn) == [] and fake_llm.calls == []


async def test_rerun_does_not_duplicate(ctx, fake_llm):
    await digest.step_digest(ctx)
    count = len(_children(ctx.conn))
    assert count == 3                        # sahte model ilk üç bağlantıyı döndürür
    await digest.step_digest(ctx)
    assert len(_children(ctx.conn)) == count and len(fake_llm.calls_for("digest_extract")) == 1
    # Sayı yeniden işlense bile aynı adres ikinci kez yazılmaz.
    issue = ctx.conn.execute("SELECT * FROM items WHERE kind='digest'").fetchone()
    extra = repo_items.extra_of(issue)
    del extra["digested"]
    repo_items.set_extra(ctx.conn, issue["id"], extra)
    await digest.step_digest(ctx)
    assert len(_children(ctx.conn)) == count


async def test_feed_full_text_is_used_without_fetching(ctx, fake_llm):
    conn = ctx.conn
    issue = conn.execute("SELECT * FROM items WHERE kind='digest'").fetchone()
    repo_items.set_content(conn, issue["id"], "Akıştan gelen tam metin. " * 80, "ok")
    repo_items.set_extra(conn, issue["id"], {"links": [["https://ornek.dev/yazi", "Bir yazı"],
                                                       ["https://tldr.tech/ai/abone", "Abone ol"],
                                                       ["https://cdn.ornek.dev/a.png", ""]]})
    await digest.step_digest(ctx)
    assert ctx.extras["state"]["requests"] == []
    assert [c["url"] for c in _children(conn)] == ["https://ornek.dev/yazi"]
    assert "tldr.tech" not in fake_llm.calls[0].variables["baglantilar"]


async def test_non_digest_newsletters_are_skipped(ctx, fake_llm):
    conn = ctx.conn
    conn.execute("DELETE FROM items")
    source = repo_sources.get_by_key(conn, "latentspace")
    repo_items.insert_items(conn, source, [RawItem(external_id="l1", kind="article", url="https://www.latent.space/p/x",
                                                   title="Uzun yazı")], partial_chars=1200)
    await digest.step_digest(ctx)
    assert fake_llm.calls == [] and ctx.bulletin.stats["digest_issues"] == 0
