"""Akış bulma ve adres çözümleme: taklit HTTP ve kayıtlı sayfalarla (adım 11.2)."""
import httpx
import pytest

from haberajansi.db import repo_discovery, repo_sources
from haberajansi.sources import autodiscover
from haberajansi.sources.autodiscover import NoFeed
from haberajansi.sources.http import HttpClient, HttpError
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_bytes, fixture_text

FEED = fixture_bytes("feed_simonwillison.xml")
CHANNEL_FEED = fixture_bytes("youtube_aiengineer.xml")
RELEASES = fixture_bytes("feed_claude_code_releases.xml")
CHANNEL_ID = "UCLKPca3kwwd-B59HNr-_lvA"


@pytest.fixture
def web(cfg, clock):
    """Adres → yanıt eşlemesiyle taklit HTTP. Yanıt: metin, bayt ya da durum kodu. İstenen adresler kaydedilir."""
    pages: dict[str, object] = {}
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        query = f"?{request.url.query.decode()}" if request.url.query else ""
        url = f"{request.url.scheme}://{request.url.host}{request.url.path}{query}"
        seen.append(url)
        body = pages.get(url, pages.get(url.split("?")[0], 404))
        if isinstance(body, int):
            return httpx.Response(body)
        if body == "baglanti-hatasi":
            raise httpx.ConnectError("ad çözülemedi")
        return httpx.Response(200, content=body if isinstance(body, bytes) else str(body).encode())

    http = HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler))
    http.pages, http.seen = pages, seen
    return http


def youtube_pages(web):
    web.pages["https://www.youtube.com/oembed"] = fixture_text("youtube_oembed.json")
    web.pages["https://www.youtube.com/@aiDotEngineer"] = fixture_text("youtube_channel_head.html")
    web.pages[f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"] = CHANNEL_FEED


async def test_feed_found_from_link_tag(web):
    web.pages["https://simonwillison.net/"] = fixture_text("home_with_feed.html")
    web.pages["https://simonwillison.net/atom/everything/"] = FEED
    found = await autodiscover.resolve(web, "simonwillison.net")
    assert (found.kind, found.category, found.url) == ("rss", "blog", "https://simonwillison.net/atom/everything/")
    assert found.name == "Simon Willison's Weblog" and found.site_key == "simonwillison.net"
    assert found.home_url == "https://simonwillison.net" and found.options == {}
    assert web.seen == ["https://simonwillison.net/", "https://simonwillison.net/atom/everything/"]


async def test_feed_found_from_common_path_when_no_tag(web):
    home = fixture_text("home_without_feed.html")
    assert autodiscover.feed_links(home, "https://eugeneyan.com/") == []
    web.pages["https://eugeneyan.com/"] = home
    web.pages["https://eugeneyan.com/feed"] = "<html><body>Sayfa bulunamadı</body></html>"     # akış değil
    web.pages["https://eugeneyan.com/index.xml"] = FEED
    found = await autodiscover.resolve(web, "https://eugeneyan.com/")
    assert found.url == "https://eugeneyan.com/index.xml"
    assert web.seen[1:] == [f"https://eugeneyan.com{p}" for p in ("/feed", "/rss.xml", "/atom.xml", "/index.xml")]


async def test_no_feed_anywhere(web):
    web.pages["https://eugeneyan.com/"] = fixture_text("home_without_feed.html")
    with pytest.raises(NoFeed, match="akış bulunamadı"):
        await autodiscover.resolve(web, "https://eugeneyan.com/")
    assert len(web.seen) == 1 + len(autodiscover.COMMON_PATHS)
    # Etiket var ama gösterdiği adres akış değilse yaygın yollara geçilir; onlar da yoksa no_feed.
    web.pages["https://bozuk.example/"] = '<link rel="alternate" type="application/rss+xml" href="/rss">'
    web.pages["https://bozuk.example/rss"] = "akış değil"
    with pytest.raises(NoFeed):
        await autodiscover.resolve(web, "bozuk.example")
    for bad in ("", "ftp://x.example/a", "https://tekkelime"):
        with pytest.raises(NoFeed, match="geçerli değil"):
            await autodiscover.resolve(web, bad)


async def test_feed_address_and_unreachable_home(web):
    web.pages["https://blog.example/yazilar/atom.xml"] = FEED
    found = await autodiscover.resolve(web, "https://blog.example/yazilar/atom.xml")
    assert (found.url, found.site_key, found.home_url) == ("https://blog.example/yazilar/atom.xml", "blog.example",
                                                           "https://blog.example")
    # Ana sayfa bot korumasıyla 403 dönse de açık akış yaygın yoldan bulunur.
    web.pages["https://korumali.example/"] = 403
    web.pages["https://korumali.example/feed.xml"] = FEED
    assert (await autodiscover.resolve(web, "korumali.example")).url == "https://korumali.example/feed.xml"
    # Yalın alan adı açılmıyorsa (bağlantı hatası) www. ile denenir.
    web.pages["https://yalin.example/"] = "baglanti-hatasi"
    web.pages["https://www.yalin.example/"] = '<link rel="alternate" type="application/rss+xml" href="/feed">'
    web.pages["https://www.yalin.example/feed"] = FEED
    found = await autodiscover.resolve(web, "yalin.example")
    assert (found.url, found.site_key, found.home_url) == ("https://www.yalin.example/feed", "yalin.example",
                                                           "https://www.yalin.example")
    # Göreli adresli etiket, yorum akışı sonda.
    links = autodiscover.feed_links('<link rel="alternate" type="application/rss+xml" href="/comments/feed/">'
                                    '<link type="application/atom+xml" rel="alternate" href="feed.atom">'
                                    '<link rel="stylesheet" href="/a.css"><link rel="alternate" hreflang="tr" href="/tr">',
                                    "https://x.example/blog/")
    assert links == ["https://x.example/blog/feed.atom", "https://x.example/comments/feed/"]


async def test_youtube_video_resolves_to_channel(web):
    youtube_pages(web)
    found = await autodiscover.resolve(web, "https://youtu.be/_fHTqOs5wQA?t=30")
    assert (found.kind, found.category, found.name) == ("youtube", "youtube", "AI Engineer")
    assert found.url == f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
    assert found.site_key == f"yt:{CHANNEL_ID}" and found.options == {"channel_id": CHANNEL_ID}
    assert found.home_url == f"https://www.youtube.com/channel/{CHANNEL_ID}"
    assert web.seen[0].startswith("https://www.youtube.com/oembed?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3D_fHTqOs5wQA")
    # Kanal adresi ve kanal akışı doğrudan çözülür; ad akıştan gelir.
    web.seen.clear()
    for address in (f"https://www.youtube.com/channel/{CHANNEL_ID}/videos", f"youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"):
        direct = await autodiscover.resolve(web, address)
        assert direct.options == {"channel_id": CHANNEL_ID} and direct.name == "AI Engineer"
    assert all("oembed" not in url and "@" not in url for url in web.seen)
    handle = await autodiscover.resolve(web, "https://www.youtube.com/@aiDotEngineer")
    assert handle.site_key == f"yt:{CHANNEL_ID}"
    web.pages["https://www.youtube.com/oembed"] = 400                     # kaldırılmış video
    with pytest.raises(NoFeed, match="video bilgisi"):
        await autodiscover.resolve(web, "https://www.youtube.com/watch?v=aaaaaaaaaaa")
    web.pages["https://www.youtube.com/oembed"] = 503                     # geçici hata NoFeed değildir
    with pytest.raises(HttpError):
        await autodiscover.resolve(web, "https://www.youtube.com/watch?v=aaaaaaaaaaa")


async def test_github_and_reddit_addresses(web):
    web.pages["https://github.com/anthropics/claude-code/releases.atom"] = RELEASES
    found = await autodiscover.resolve(web, "https://github.com/anthropics/claude-code/tree/main/docs")
    assert (found.kind, found.category, found.url) == ("rss", "arac", "https://github.com/anthropics/claude-code/releases.atom")
    assert found.options == {"release": True, "repo": "anthropics/claude-code"}
    assert found.name == "claude-code sürümleri" and found.site_key == "github.com/anthropics/claude-code"
    for bad in ("https://github.com/anthropics", "https://github.com/yok/depo"):
        with pytest.raises(NoFeed, match="depo adresi"):
            await autodiscover.resolve(web, bad)
    web.seen.clear()
    found = await autodiscover.resolve(web, "reddit.com/r/LocalLLM/comments/abc/x/")
    assert (found.kind, found.category, found.url, found.name) == ("reddit", "topluluk", "https://www.reddit.com/r/LocalLLM/",
                                                                   "r/LocalLLM")
    assert found.options == {"subreddit": "LocalLLM"} and web.seen == []         # Reddit'e istek yapılmaz
    with pytest.raises(NoFeed, match="topluluk adresi"):
        await autodiscover.resolve(web, "https://www.reddit.com/user/biri")


async def test_pending_youtube_mentions_get_channel_keys(web, conn, cfg):
    sync_sources(conn, cfg.sources)
    youtube_pages(web)
    via = [repo_sources.get_by_key(conn, key).id for key in ("hackernews", "reddit-localllama")]

    def pending(video, source_id):
        repo_discovery.add_mention(conn, site_key="yt:pending", site_kind="youtube", title="Bir video", signal="hn",
                                   url=f"https://www.youtube.com/watch?v={video}", via_source_id=source_id,
                                   strength=1.0, item_id=None)

    pending("_fHTqOs5wQA", via[0])
    pending("_fHTqOs5wQA", via[1])
    pending("bbbbbbbbbbb", via[0])
    assert await autodiscover.resolve_pending_youtube(conn, cfg, web) == 3
    keys = [r["site_key"] for r in conn.execute("SELECT site_key FROM link_mentions ORDER BY id")]
    assert keys == [f"yt:{CHANNEL_ID}"] * 3
    # İki video, iki oEmbed isteği; kanal sayfası bir kez çekilir.
    assert sum("oembed" in url for url in web.seen) == 2 and sum("@aiDotEngineer" in url for url in web.seen) == 1
    row = repo_discovery.candidate_by_key(conn, f"yt:{CHANNEL_ID}")
    assert (row["name"], row["status"], row["site_kind"]) == ("AI Engineer", "new", "youtube")
    assert row["feed_url"].endswith(f"channel_id={CHANNEL_ID}")
    # Kaldırılmış video bir daha denenmez; geçici hatada anma bekler; aynı anma yeniden gelirse çoğalmaz.
    web.seen.clear()
    web.pages["https://www.youtube.com/oembed"] = 404
    pending("ccccccccccc", via[0])
    pending("_fHTqOs5wQA", via[0])
    assert await autodiscover.resolve_pending_youtube(conn, cfg, web) == 0
    keys = [r["site_key"] for r in conn.execute("SELECT site_key FROM link_mentions ORDER BY id")]
    assert keys == [f"yt:{CHANNEL_ID}"] * 3 + ["yt:unknown", "yt:unknown"]
    web.pages["https://www.youtube.com/oembed"] = 503
    pending("ddddddddddd", via[0])
    assert await autodiscover.resolve_pending_youtube(conn, cfg, web) == 0
    assert conn.execute("SELECT COUNT(*) FROM link_mentions WHERE site_key='yt:pending'").fetchone()[0] == 1
