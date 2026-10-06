"""/kaynaklar, /kaynak_ekle ve kaynaklar disa-aktar (adım 11.4)."""
from datetime import timedelta

import pytest
import yaml

from haberajansi import cli, timeutil
from haberajansi.bot import commands
from haberajansi.bot.context import BotContext
from haberajansi.config import SourcesFile
from haberajansi.db import repo_discovery, repo_sources
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_bytes, fixture_text
from tests.unit.test_autodiscover import CHANNEL_ID, web, youtube_pages  # noqa: F401
from tests.unit.test_discovery_flow import deliver, trial_source
from tests.unit.test_scheduler import at

FEED = fixture_bytes("feed_simonwillison.xml")


@pytest.fixture
def ctx(conn, cfg, clock, messenger, web):  # noqa: F811
    sync_sources(conn, cfg.sources)
    return BotContext(conn=conn, cfg=cfg, messenger=messenger, http=web)


def last(messenger):
    return messenger.sent[-1].text


def delivered(conn, key, count, days_ago=1):
    source = repo_sources.get_by_key(conn, key)
    for n in range(count):
        story = deliver(conn, source, f"{key} haberi {n}", "must" if n % 2 else "skim")
        conn.execute("UPDATE stories SET delivered_at=? WHERE id=?",
                     (timeutil.iso(timeutil.now() - timedelta(days=days_ago)), story))


async def test_sources_screen_has_two_layers(ctx, conn, cfg, clock, messenger):
    at(clock, 20, 9)
    delivered(conn, "hackernews", 3)
    delivered(conn, "simonwillison", 5)
    delivered(conn, "openai-news", 3)
    delivered(conn, "latentspace", 4, days_ago=31)                 # 30 günden eski: sayılmaz
    trial = trial_source(conn, cfg, "Deneme Blog", "deneme.example")
    delivered(conn, trial.key, 1)
    conn.execute("UPDATE sources SET status='paused' WHERE key='webrazzi-yz'")
    conn.execute("UPDATE sources SET status='removed' WHERE key='lobsters-ai'")
    repo_discovery.upsert_candidate(conn, "aday.example", "web", status="suggested", home_url="https://aday.example",
                                    suggested_at=timeutil.iso())
    repo_discovery.upsert_candidate(conn, "akissiz.example", "web", status="no_feed", suggested_at=timeutil.iso())
    repo_discovery.upsert_candidate(conn, "reddedilen.example", "web", status="never")
    at(clock, 26, 9)
    await commands.dispatch(ctx, "kaynaklar")
    lines = last(messenger).splitlines()
    assert lines[:5] == ["<b>Ana kaynaklar</b> (48)", "<i>Son 30 günde üst kademeye giren haber sayısına göre.</i>",
                         "• Simon Willison · 5", "• Hacker News · 3", "• OpenAI · 3"]
    assert lines[5].startswith("Bu sürede üst kademeye girmeyenler: ") and "Latent Space" in lines[5]
    assert "Webrazzi" not in lines[5] and "Lobsters" not in lines[5] and "Deneme Blog" not in lines[5]
    second = lines[lines.index("<b>Yeni çıkan, göz atılabilir</b>"):]
    assert second[1:4] == ["• Deneme Blog · deneme, 15 gün kaldı · 1 haber üst kademede",
                           "• akissiz.example · önerildi, akışı yok",
                           '• <a href="https://aday.example">aday.example</a> · önerildi, kararını bekliyor']
    assert second[4:] == ["", "<b>Duraklatılanlar</b>", "Webrazzi Yapay Zekâ", "",
                          "Yeni kaynak eklemek için: /kaynak_ekle &lt;adres&gt;"]
    assert "reddedilen.example" not in last(messenger)


async def test_sources_screen_without_trials(ctx, messenger):
    await commands.dispatch(ctx, "kaynaklar")
    text = last(messenger)
    assert "Deneme süresinde kaynak ya da bekleyen öneri yok." in text and "Duraklatılanlar" not in text
    assert text.splitlines()[2].startswith("Ahead of AI, AI Engineer, ")            # hiç katkı yokken düz liste, ada göre


async def test_source_add_creates_the_right_kind(ctx, conn, cfg, clock, messenger, web):  # noqa: F811
    web.pages["https://yeni-blog.example/"] = '<link rel="alternate" type="application/rss+xml" href="/rss.xml">'
    web.pages["https://yeni-blog.example/rss.xml"] = FEED
    web.pages["https://akis.example/atom.xml"] = FEED
    web.pages["https://github.com/astral-sh/uv/releases.atom"] = fixture_bytes("feed_claude_code_releases.xml")
    youtube_pages(web)
    conn.execute("DELETE FROM sources WHERE key='yt-aiengineer'")         # kayıtlı kanalı yeniden ekleyebilmek için
    cases = [("yeni-blog.example", "rss", "blog", "https://yeni-blog.example/rss.xml", {}, "akış"),
             ("https://akis.example/atom.xml", "rss", "blog", "https://akis.example/atom.xml", {}, "akış"),
             ("https://www.youtube.com/watch?v=_fHTqOs5wQA", "youtube", "youtube",
              f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}", {"channel_id": CHANNEL_ID}, "YouTube kanalı"),
             ("https://www.reddit.com/r/LocalLLM/", "reddit", "topluluk", "https://www.reddit.com/r/LocalLLM/",
              {"subreddit": "LocalLLM"}, "Reddit topluluğu"),
             ("https://github.com/astral-sh/uv", "rss", "arac", "https://github.com/astral-sh/uv/releases.atom",
              {"release": True, "repo": "astral-sh/uv"}, "GitHub sürüm akışı")]
    for address, kind, category, url, options, label in cases:
        before = {s.id for s in repo_sources.list_sources(conn)}
        await commands.dispatch(ctx, "kaynak_ekle", address)
        [source] = [s for s in repo_sources.list_sources(conn) if s.id not in before]
        assert (source.kind, source.category, source.url, source.options) == (kind, category, url, options), address
        assert (source.status, source.added_by, source.schedule) == ("trial", "user", "daily")
        assert timeutil.parse_iso(source.trial_until) == clock.now() + timedelta(days=21)
        assert last(messenger) == (f"{source.name} ({label}) eklendi, 21 gün deneme süresinde. "
                                   "Haberleri sıradaki bültenden itibaren görünür.")
    keys = [s.key for s in repo_sources.list_sources(conn) if s.added_by == "user"]
    assert keys == ["yeni-blog-example", "akis-example", "yt-ai-engineer", "reddit-localllm", "uv-releases"]
    # Eklenen kaynak çekilecekler arasındadır ve dosya eşitlemesi ona dokunmaz.
    sync_sources(conn, cfg.sources)
    assert repo_sources.get_by_key(conn, "uv-releases").status == "trial"
    assert "uv-releases" in {s.key for s in repo_sources.list_sources(conn, schedule="daily", statuses=("active", "trial"))}


async def test_source_add_existing_paused_and_removed(ctx, conn, clock, messenger, web):  # noqa: F811
    web.pages["https://simonwillison.net/"] = fixture_text("home_with_feed.html")
    web.pages["https://simonwillison.net/atom/everything/"] = FEED
    count = len(repo_sources.list_sources(conn))
    await commands.dispatch(ctx, "kaynak_ekle", "https://simonwillison.net/")
    assert last(messenger) == "Simon Willison zaten takipte."
    await commands.dispatch(ctx, "kaynak_ekle", "reddit.com/r/localllama")
    assert last(messenger) == "r/LocalLLaMA zaten takipte."
    source = repo_sources.get_by_key(conn, "simonwillison")
    conn.execute("UPDATE sources SET status='paused', fail_streak_days=9 WHERE id=?", (source.id,))
    await commands.dispatch(ctx, "kaynak_ekle", "simonwillison.net")
    assert last(messenger) == "Simon Willison yeniden açıldı; sıradaki bültenden itibaren çekilecek."
    again = repo_sources.get(conn, source.id)
    assert (again.status, again.fail_streak_days, again.trial_until) == ("active", 0, None)
    conn.execute("UPDATE sources SET status='removed' WHERE id=?", (source.id,))
    await commands.dispatch(ctx, "kaynak_ekle", "simonwillison.net")
    assert last(messenger).startswith("Simon Willison (akış) yeniden eklendi, 21 gün deneme süresinde.")
    assert repo_sources.get(conn, source.id).status == "trial" and len(repo_sources.list_sources(conn)) == count


async def test_source_add_without_feed_gives_clear_answer(ctx, conn, messenger, web):  # noqa: F811
    count = len(repo_sources.list_sources(conn))
    await commands.dispatch(ctx, "kaynak_ekle")
    assert last(messenger).startswith("Kullanım: /kaynak_ekle &lt;adres&gt;")
    web.pages["https://eugeneyan-kopya.example/"] = fixture_text("home_without_feed.html")
    await commands.dispatch(ctx, "kaynak_ekle", "eugeneyan-kopya.example")
    assert last(messenger) == ("Bu adresi kaynak olarak ekleyemedim: akış bulunamadı. Sitenin akış (RSS ya da Atom) "
                               "adresini biliyorsan onu doğrudan verebilirsin.")
    await commands.dispatch(ctx, "kaynak_ekle", "bu bir adres değil")
    assert "adres geçerli değil" in last(messenger)
    web.pages["https://www.youtube.com/oembed"] = 503
    await commands.dispatch(ctx, "kaynak_ekle", "https://youtu.be/aaaaaaaaaaa")
    assert last(messenger) == "Adrese şu an ulaşamadım (HTTP 503). Biraz sonra yeniden dener misin?"
    assert len(repo_sources.list_sources(conn)) == count


async def test_help_lists_source_commands(ctx, messenger):
    await commands.dispatch(ctx, "yardim")
    assert "/kaynaklar ·" in last(messenger) and "/kaynak_ekle ·" in last(messenger)


def test_export_writes_added_sources_as_yaml(project, conn, cfg, clock, capsys):
    sync_sources(conn, cfg.sources)
    assert yaml.safe_load(cli.export_sources(conn)) == {"sources": []}
    trial_source(conn, cfg, "Deneme Blog", "deneme.example")
    from haberajansi.sources import autodiscover
    from haberajansi.weekly import discovery
    discovery.add_source(conn, cfg, autodiscover.github_releases("https://github.com/astral-sh/uv"), added_by="discovery")
    conn.close()
    assert cli.main(["kaynaklar", "disa-aktar"]) == 0
    out = capsys.readouterr().out
    assert "# deneme-example: durum trial, ekleyen user, 2026-10-05" in out and "2 kaynak" in out
    specs = SourcesFile.model_validate(yaml.safe_load(out)).sources                  # sources.yaml biçimiyle uyumlu
    assert [(s.key, s.kind, s.category) for s in specs] == [("deneme-example", "rss", "blog"), ("uv-releases", "rss", "arac")]
    assert specs[1].options == {"release": True, "repo": "astral-sh/uv"} and specs[0].url == "https://deneme.example/feed"
