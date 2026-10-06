"""Yükselen depolar: kayıtlı sayfalarla (adım 10.5)."""
import json

import httpx
import pytest

from haberajansi.llm.base import LLMError
from haberajansi.sources import github_trending
from haberajansi.sources.base import FetchError
from haberajansi.sources.http import HttpClient
from haberajansi.sources.sync import sync_sources
from haberajansi.weekly import run as weekly_run
from tests.conftest import fixture_text
from tests.unit.test_scheduler import at, owner  # noqa: F401

GENERAL = fixture_text("github_trending_weekly.html")
PYTHON = fixture_text("github_trending_python_weekly.html")


@pytest.fixture
def web(conn, cfg, clock, owner, fake_llm, monkeypatch):  # noqa: F811
    sync_sources(conn, cfg.sources)
    monkeypatch.setattr(weekly_run, "SECTION_ORDER", ("trending",))
    state = {"general": GENERAL, "python": PYTHON, "urls": []}

    def handler(request: httpx.Request) -> httpx.Response:
        state["urls"].append(str(request.url))
        if request.url.host != "github.com":
            return httpx.Response(404)
        return httpx.Response(200, text=state["python" if "/python" in request.url.path else "general"])

    state["http"] = lambda: HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler))
    at(clock, 11, 10, 5)
    return state


async def report(conn, cfg, web, messenger):
    async with web["http"]() as http:
        return await weekly_run.run_weekly(conn, cfg, messenger=messenger, http=http)


def test_recorded_page_is_parsed():
    repos = github_trending.parse(GENERAL)
    assert len(repos) >= 10 and len({r.name for r in repos}) == len(repos)
    first = repos[0]
    assert (first.name, first.language, first.stars, first.stars_week) == ("mvschwarz/openrig", "TypeScript", 5374, 3776)
    assert first.description.startswith("Build your own network of agents") and first.url == "https://github.com/mvschwarz/openrig"
    assert all("/" in r.name and r.stars_week > 0 and "<" not in r.description for r in repos)
    assert sum(1 for r in repos if r.description) >= 10
    assert len(github_trending.parse(PYTHON)) == 15
    for broken in ("<html><body>GitHub yeniden tasarlandı</body></html>", ""):
        with pytest.raises(FetchError):
            github_trending.parse(broken)


async def test_model_picks_and_links_come_from_repo_names(web, conn, cfg, messenger, fake_llm):
    merged = list(dict.fromkeys(r.name for r in [*github_trending.parse(GENERAL), *github_trending.parse(PYTHON)]))
    assert len(merged) == 24                                          # iki sayfa, ortak depolar bir kez
    fake_llm.script("trending_pick", {"items": [{"id": merged.index("VectifyAI/PageIndex") + 1, "not_tr": "Belgeleri vektörsüz dizinleyen RAG aracı."},
                                                {"id": 1, "not_tr": "Kodlama ajanlarından takım kurar."},
                                                {"id": 999, "not_tr": "Girdide olmayan kimlik."},
                                                {"id": 1, "not_tr": "Yinelenen kimlik."}]})
    result = await report(conn, cfg, web, messenger)
    assert result.notices == [] and len(result.stats["trending_repos"]) == 24
    assert web["urls"] == ["https://github.com/trending?since=weekly", "https://github.com/trending/python?since=weekly"]
    assert messenger.sent[-1].text == (
        '<b>Yükselen depolar</b>\n'
        '• <a href="https://github.com/VectifyAI/PageIndex">VectifyAI/PageIndex</a> · bu hafta +2.860 yıldız\n'
        '  Belgeleri vektörsüz dizinleyen RAG aracı.\n'
        '• <a href="https://github.com/mvschwarz/openrig">mvschwarz/openrig</a> · bu hafta +3.776 yıldız\n'
        '  Kodlama ajanlarından takım kurar.')
    payload = json.loads(fake_llm.calls_for("trending_pick")[0].variables["depolar_json"])
    assert payload[0] == {"id": 1, "name": "mvschwarz/openrig", "language": "TypeScript", "stars_week": 3776,
                          "description": payload[0]["description"]} and len(payload) == 24


async def test_model_failure_shows_top_five_by_stars(web, conn, cfg, messenger, fake_llm):
    for _ in range(3):
        fake_llm.script("trending_pick", LLMError("yanıt yok"))
    result = await report(conn, cfg, web, messenger)
    text = messenger.sent[-1].text
    stars = [r["stars_week"] for r in result.stats["trending_repos"]]
    shown = [int(part.split("+")[1].split(" ")[0].replace(".", "")) for part in text.splitlines() if "bu hafta +" in part]
    assert shown == sorted(stars, reverse=True)[:5] and result.stats["trending_fallback"] is True
    assert "Give your AI agent eyes to see the entire internet." in text           # deponun kendi açıklaması


async def test_unparseable_page_skips_section(web, conn, cfg, messenger, fake_llm):
    web["general"] = web["python"] = "<html><body><main>yeni tasarım</main></body></html>"
    result = await report(conn, cfg, web, messenger)
    assert result.stage == "sent" and result.notices == ["Yükselen depolar bölümü hazırlanamadı."]
    assert len(messenger.sent) == 1 and fake_llm.calls_for("trending_pick") == []
    row = conn.execute("SELECT last_error, fail_streak_days FROM sources WHERE kind='github_trending'").fetchone()
    assert "ayrıştırılamadı" in row["last_error"] and row["fail_streak_days"] == 1


async def test_one_broken_page_and_empty_pick(web, conn, cfg, messenger, fake_llm):
    web["python"] = "bozuk"
    fake_llm.script("trending_pick", {"items": []})
    result = await report(conn, cfg, web, messenger)
    assert len(result.stats["trending_repos"]) == 12 and result.notices == []
    assert messenger.sent[-1].text == ("<b>Yükselen depolar</b>\nBu hafta yükselenler arasında yapay zekâ ile ilgili "
                                       "depo çıkmadı.")
