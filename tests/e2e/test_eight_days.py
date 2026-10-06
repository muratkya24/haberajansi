"""Sekiz günlük benzetim: her gün yeni maddeler, arada oylar ve okundu işaretleri, sekizinci gün haftalık rapor.

Zamanlayıcı sahte saatle günde bir kez tetiklenir; kaynaklar kayıtlı akışlardan ve o gün için üretilen
girdilerden gelir; model sahte sağlayıcıdır (adım 14.5).
"""
import hashlib
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest

from haberajansi import timeutil
from haberajansi.bot import callbacks
from haberajansi.bot.context import BotContext
from haberajansi.bot.messenger import keyboard_from_json
from haberajansi.db import repo_bulletins, repo_discovery, repo_sources, repo_state, repo_stories
from haberajansi.llm.providers import fake
from haberajansi.llm.schemas import CATEGORIES
from haberajansi.sources.http import HttpClient
from haberajansi.sources.sync import sync_sources
from haberajansi.weekly import learning_path
from tests.conftest import fixture_bytes
from tests.unit.test_pipeline_compose import FIXTURES
from tests.unit.test_scheduler import make, owner  # noqa: F401

pytestmark = pytest.mark.e2e
IST = ZoneInfo("Europe/Istanbul")
START = datetime(2026, 10, 4, 8, 5, tzinfo=IST)            # pazar; sekizinci gün 11 Ekim pazar
EMPTY_FEED = b'<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>bos</title></feed>'
WEEKLY = {"openrouter.ai": "openrouter_models.json", "github.com/trending/python": "github_trending_python_weekly.html",
          "github.com/trending": "github_trending_weekly.html"}


def title(n: int) -> str:
    """Birbirine benzemeyen başlık (başlık benzerliğiyle birleşmesinler)."""
    return hashlib.sha1(f"sim-{n}".encode()).hexdigest()


def triage_of(text: str, tag_keys: list[str]) -> tuple[int, str, str]:
    """Sahte modelin bu başlığa vereceği (ilgi puanı, kategori, etiket)."""
    h = fake._hash(text)
    return h % 11, CATEGORIES[(h // 11) % len(CATEGORIES)], tag_keys[(h // 97) % len(tag_keys)]


def find(tag_keys, used, predicate) -> str:
    for n in range(20000):
        candidate = title(n)
        if candidate not in used and predicate(*triage_of(candidate, tag_keys)):
            used.add(candidate)
            return candidate
    raise AssertionError("uygun başlık bulunamadı")


def atom(entries: list[tuple[str, str, datetime]]) -> bytes:
    rows = "".join(f"<entry><id>{url}</id><title>{name}</title><link href='{url}'/>"
                   f"<updated>{when.astimezone(ZoneInfo('UTC')):%Y-%m-%dT%H:%M:%SZ}</updated>"
                   f"<summary>{name} hakkında kısa özet.</summary></entry>" for name, url, when in entries)
    return (b'<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Simon</title>'
            + rows.encode() + b"</feed>")


@pytest.fixture
def world(conn, cfg, clock, owner, fake_llm, messenger, monkeypatch):  # noqa: F811
    sync_sources(conn, cfg.sources)
    cfg.settings.discovery.min_data_days = 7                # benzetim sekiz gün sürüyor
    tag_keys = [t.key for t in cfg.tags]
    state = {"day": 1, "blog": {}, "hn": {}}

    def handler(request: httpx.Request) -> httpx.Response:
        url, day = str(request.url), state["day"]
        if "hn.algolia.com/api/v1/items" in url:
            return httpx.Response(200, content=fixture_bytes("hn_item.json"))
        if "hn.algolia.com" in url and day > 1:
            return httpx.Response(200, json={"hits": state["hn"].get(day, [])})
        if "simonwillison.net/atom" in url and day > 1:
            return httpx.Response(200, content=atom(state["blog"].get(day, [])))
        if "yeni-site.example" in url:
            if url.rstrip("/").endswith("example"):
                return httpx.Response(200, text='<link rel="alternate" type="application/rss+xml" href="/feed">')
            return httpx.Response(200, content=fixture_bytes("feed_latentspace.xml")) if url.endswith("/feed") else httpx.Response(404)
        for marker, name in {**WEEKLY, **FIXTURES}.items():
            if marker in url:
                return httpx.Response(200, content=fixture_bytes(name))
        if "sitemap" in url:
            return httpx.Response(200, content=b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>')
        return httpx.Response(200, content=EMPTY_FEED)       # kaydı olmayan kaynak: boş ama geçerli akış

    original = HttpClient.__init__

    def init(self, settings, *, transport=None, **kwargs):
        original(self, settings, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(HttpClient, "__init__", init)
    state.update(conn=conn, cfg=cfg, clock=clock, messenger=messenger, tags=tag_keys, used=set(),
                 scheduler=make(conn, cfg, messenger), ctx=BotContext(conn=conn, cfg=cfg, messenger=messenger))
    return state


async def run_day(world, day: int, *, weekly: bool = False):
    """O günün 08:05'inde (haftalık için 10:05'inde) zamanlayıcıyı bir kez tetikler; hazırlanan kaydı döndürür."""
    world["day"] = day
    moment = START + timedelta(days=day - 1) + (timedelta(hours=2) if weekly else timedelta())
    world["clock"].set(moment)
    assert await world["scheduler"].tick(), f"gün {day}: iş başlamadı"
    await world["scheduler"].wait_idle()
    bulletin = repo_bulletins.latest(world["conn"], "weekly" if weekly else "daily")
    assert bulletin.stage == "sent", (day, bulletin.stage, bulletin.error)
    return bulletin


def story_by_title(conn, name: str):
    return conn.execute("SELECT * FROM stories WHERE title=?", (name,)).fetchone()


async def press(world, story_id: int, data: str) -> None:
    row = world["conn"].execute("SELECT * FROM bulletin_messages WHERE section='must' AND ref_id=? ORDER BY id DESC",
                                (story_id,)).fetchone()
    await callbacks.handle(world["ctx"], data, "cb", row["message_id"], keyboard_from_json(row["keyboard"]))


async def test_eight_days(world):
    conn, cfg, tags = world["conn"], world["cfg"], world["tags"]
    used = world["used"]
    # Oy verilecek haber (2. gün, en yüksek ilgi) ve 3. günün ikizleri: aynı ilgi ve kategori, farklı etiket.
    voted = find(tags, used, lambda r, c, t: r == 10)
    _, _, liked_tag = triage_of(voted, tags)
    twin_liked = find(tags, used, lambda r, c, t: r == 5 and t == liked_tag)
    _, twin_category, _ = triage_of(twin_liked, tags)
    twin_plain = find(tags, used, lambda r, c, t: r == 5 and c == twin_category and t != liked_tag)
    for day in range(2, 9):
        when = START + timedelta(days=day - 1, hours=-2)
        names = [find(tags, used, lambda r, c, t: 2 <= r <= 8) for _ in range(5)]
        if day == 2:
            names.append(voted)
        if day == 3:
            names += [twin_plain, twin_liked]               # beğenilmeyen etiketli olan önce eklenir
        world["blog"][day] = [(name, f"https://simonwillison.net/2026/sim/{name[:12]}", when) for name in names]
        # Hacker News'te dört ayrı gün aynı yeni siteye bağlanan hikâye (kaynak keşfinin kanıtı).
        if day in (2, 3, 5, 6):
            stamp = when.astimezone(ZoneInfo("UTC"))
            world["hn"][day] = [{"objectID": str(900000 + day), "title": f"LLM {title(50000 + day)}", "points": 140 + day,
                                 "url": f"https://yeni-site.example/yazi-{day}", "num_comments": 12, "author": "biri",
                                 "created_at": f"{stamp:%Y-%m-%dT%H:%M:%SZ}", "created_at_i": int(stamp.timestamp())}]

    top_tiers: list[set[int]] = []
    orders: dict[int, list[int]] = {}
    for day in range(1, 9):
        bulletin = await run_day(world, day)
        sections = repo_bulletins.entries(conn, bulletin.id)
        top_tiers.append({*sections.get("must", []), *sections.get("skim", [])})
        orders[day] = [sid for name in ("must", "skim", "focus", "tools", "video", "rest") for sid in sections.get(name, [])]
        everything = [sid for ids in sections.values() for sid in ids]
        assert len(everything) == len(set(everything)) == bulletin.stats["stories"]         # hiçbir haber gizlenmez
        assert bulletin.stats["sources_failed"] == 0 and bulletin.notices == []
        if day == 2:
            story = story_by_title(conn, voted)
            assert story["id"] in sections["must"] and story["delivered_tier"] == "must"
            await press(world, story["id"], f"v:{story['id']}:1")
            await press(world, story["id"], f"r:{story['id']}")
        elif sections.get("must"):
            await press(world, sections["must"][0], f"r:{sections['must'][0]}")             # her gün bir haber okunur

    # 1) Hiçbir haber iki bültende üst kademede yer almaz.
    assert all(len(tier) >= 3 for tier in top_tiers[:3])
    assert sum(len(tier) for tier in top_tiers) == len(set().union(*top_tiers))
    assert len(repo_bulletins.sent_between(conn, "daily", "2026-10-01T00:00:00Z", "2026-10-12T00:00:00Z")) == 8

    # 2) Oylar sonraki günün sırasını değiştirir: beğenilen etiketi taşıyan ikiz 0,3 puan öne geçer.
    liked, plain = story_by_title(conn, twin_liked), story_by_title(conn, twin_plain)
    assert (liked["relevance"], liked["category"]) == (plain["relevance"], plain["category"]) and liked["id"] > plain["id"]
    assert round(liked["score"] - plain["score"], 4) == cfg.settings.scoring.feedback.tag_step == 0.3
    assert orders[3].index(liked["id"]) < orders[3].index(plain["id"])
    assert repo_stories.json_field(liked, "score_parts")["feedback"] == pytest.approx(0.4)   # etiket 0,3 + kaynak 0,1
    assert plain["id"] in orders[3]                                                           # geride kalan da listede

    # 3) Sekizinci gün haftalık rapor: bütün bölümler var.
    before = len(world["messenger"].sent)
    report = await run_day(world, 8, weekly=True)
    assert report.period_key == "2026-W41" and report.notices == []
    sections = [m["section"] for m in repo_bulletins.messages(conn, report.id)]
    assert sections == ["header", "top10", "karne", "learning", "discovery", "candidate", "models", "trending"]
    texts = {m["section"]: m["body"] for m in repo_bulletins.messages(conn, report.id)}
    assert "Bu hafta 7 bülten" in texts["header"] and "Haftanın 10'u" in texts["top10"]
    assert "Bülten: 7 / 7 gün" in texts["karne"] and "Oy: 1" in texts["karne"] and "Seri: " in texts["karne"]
    assert "Tema: " in texts["learning"] and learning_path.active(conn)["week_key"] == "2026-W41"
    assert "Yeni modeller:" in texts["models"] and "bu hafta +" in texts["trending"]
    assert len(world["messenger"].sent) - before == len(sections)

    # 4) Yeterli anma biriken site önerilir; onay olmadan kaynak eklenmez, onayla deneme kaynağı olur.
    assert "<b>Yeni kaynak önerisi</b>" in texts["candidate"] and "yeni-site.example" in texts["candidate"]
    assert "4 farklı günde anıldı: Hacker News'te 4 kez (toplam 576 puan)" in texts["candidate"]
    candidate = repo_discovery.candidate_by_key(conn, "yeni-site.example")
    assert candidate["status"] == "suggested" and repo_sources.get_by_key(conn, "yeni-site-example") is None
    sent = next(m for m in world["messenger"].sent if "yeni-site.example" in m.text)
    await callbacks.handle(world["ctx"], f"c:{candidate['id']}:a", "cb", sent.message_id, sent.keyboard)
    added = repo_sources.get_by_key(conn, "yeni-site-example")
    assert added.status == "trial" and added.url == "https://yeni-site.example/feed"

    # Ertesi gün deneme kaynağı da çekilir; okunanlar ve arşiv yerinde.
    world["blog"][9] = []
    ninth = await run_day(world, 9)
    assert ninth.stats["sources"] == 48 and ninth.stats["sources_failed"] == 0
    assert len(repo_state.must_read_days(conn)) >= 6
    assert conn.execute("SELECT COUNT(*) FROM stories_fts").fetchone()[0] == \
        conn.execute("SELECT COUNT(*) FROM stories WHERE delivered_at IS NOT NULL").fetchone()[0] > 100
    assert timeutil.local_date().isoformat() == "2026-10-12"
