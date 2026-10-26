import hashlib
import json
import re

import httpx
import pytest

from haberajansi import cli, timeutil
from haberajansi.bot import render
from haberajansi.bot.messenger import keyboard_from_json
from haberajansi.db import repo_bulletins, repo_misc, repo_stories
from haberajansi.llm import registry
from haberajansi.pipeline import cluster, compose
from haberajansi.pipeline import run as run_mod
from haberajansi.pipeline.run import run_daily
from haberajansi.sources.http import HttpClient
from haberajansi.sources.sync import sync_sources
from haberajansi.tools import preview
from tests.conftest import fixture_bytes
from tests.helpers import add_item, make_ctx, story_of

FIXTURES = {
    "simonwillison.net/atom": "feed_simonwillison.xml",
    "therundown.ai/feed": "feed_therundown.xml",
    "openai.com/news/rss": "feed_openai.xml",
    "huggingface.co/blog/feed": "feed_huggingface.xml",
    "anthropics/claude-code/releases": "feed_claude_code_releases.xml",
    "webrazzi.com/feed": "feed_webrazzi.xml",
    "lobste.rs": "feed_lobsters.xml",
    "latent.space/feed": "feed_latentspace.xml",
    "UCLKPca3kwwd-B59HNr-_lvA": "youtube_aiengineer.xml",
    "hn.algolia.com": "hn_search.json",
    "daily_papers": "hf_daily_papers.json",
    "r/LocalLLaMA": "reddit_localllama_top_day.xml",
    "therundown.ai/p/": "digest_therundown.html",
}


def recorded_http(cfg):
    """Kayıtlı akışları veren sahte HTTP; kaydı olmayan kaynak 404 döner."""
    def handler(request):
        url = str(request.url)
        for marker, name in FIXTURES.items():
            if marker in url:
                return httpx.Response(200, content=fixture_bytes(name))
        return httpx.Response(404)
    return HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler))


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def add_story(ctx, n, *, relevance=7, category="arac", kind="article", source="techcrunch-ai", is_tech=True,
              brief=True, tags=(), url=None, **extra):
    item = add_item(ctx.conn, source, hashlib.sha1(f"c{n}".encode()).hexdigest(), url, kind=kind, **extra)
    cluster.attach_items(ctx)
    story = story_of(ctx.conn, item)
    repo_stories.save_triage(ctx.conn, story, status="ok", is_tech=is_tech, relevance=relevance, category=category,
                             tags=list(tags), title_tr=f"Haber {n}", one_liner_tr=f"Tek cümle {n}.",
                             actionable=False, fake=False)
    if brief:
        repo_stories.save_brief(ctx.conn, story, {"ne_cikti": f"Ne çıktı {n}.", "neden_onemli": "Önemli.",
                                                  "dikkat": None, "terimler": [], "guven": "tam", "minutes": 3}, "ok")
    return story


def _messages(conn, bulletin_id):
    return repo_bulletins.messages(conn, bulletin_id)


async def test_message_order_sections_and_keyboards(ctx, conn):
    must = [add_story(ctx, n, relevance=9, category=("guvenlik", "yapay_zeka", "is_dunyasi")[n], url=f"https://ornek.dev/m{n}",
                      discussion_url="https://news.ycombinator.com/item?id=5" if n == 0 else None) for n in range(3)]
    skim = [add_story(ctx, 10 + n, relevance=5, brief=False) for n in range(2)]
    tools = [add_story(ctx, 20, kind="release", source="claude-code-releases", brief=False)]
    rest = [add_story(ctx, 30 + n, relevance=2, brief=False) for n in range(4)]
    video = add_story(ctx, 40, kind="video", source="yt-aiengineer", url="https://www.youtube.com/watch?v=ccccccccccc",
                      brief=False)
    off = [add_story(ctx, 50, is_tech=False, brief=False)]
    digest = add_item(conn, "tldr-ai", "TLDR sayısı", kind="digest")
    cluster.attach_items(ctx)
    sections = {"must": must, "skim": skim, "tools": tools, "rest": [*rest, video], "offtopic": off,
                "digest": [story_of(conn, digest)]}
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, sections)
    ctx.stat(items_scanned=14, stories=13)
    ctx.note("Bugün 2 kaynak çekilemedi, bülten eldekilerle hazırlandı.")
    await compose.step_compose(ctx)
    rows = _messages(conn, ctx.bulletin.id)
    assert [r["section"] for r in rows] == ["header", "must", "must", "must", "skim", "tools", "closing"]
    assert [r["seq"] for r in rows] == list(range(1, 8)) and [r["ref_id"] for r in rows[1:4]] == must
    assert all(r["message_id"] is None for r in rows) and ctx.bulletin.stats["messages"] == 7
    # Yalnızca "mutlaka oku" mesajları haberin bağlantı önizlemesini (görselini) taşır.
    assert [r["preview_url"] for r in rows] == [None, "https://ornek.dev/m0", "https://ornek.dev/m1",
                                                "https://ornek.dev/m2", None, None, None]
    header = rows[0]["body"]
    assert header.startswith("☀️ <b>Günaydın!</b>\n<i>5 Ekim Pazartesi · okuma süresi yaklaşık 1 dk</i>\n"
                             "<i>14 madde tarandı, 13 haber</i>")
    assert "📌 <b>BUGÜNÜN ÖNE ÇIKANLARI</b>\n\n1️⃣ 🔐 Haber 0\n2️⃣ 🤖 Haber 1\n3️⃣ 💰 Haber 2" in header
    assert "📬 <b>Bültende ayrıca</b>\n⚡ 2 kısa haber\n🛠️ 1 araç sürümü" in header      # video "geri kalan"da
    assert "<i>Not: Bugün 2 kaynak çekilemedi, bülten eldekilerle hazırlandı.</i>" in header and "sakin" not in header
    assert rows[1]["body"].startswith("1️⃣ <b>Haber 0</b>\n🔐 <i>Güvenlik · 3 dk okuma</i>\n\n"     # tek kaynak yazılmaz
                                      "📝 <b>Ne oldu?</b>\nNe çıktı 0.\n\n💡 <b>Neden önemli?</b>\nÖnemli.")
    keyboard = keyboard_from_json(rows[1]["keyboard"])
    assert [b.text for b in keyboard[0]] == ["Aç ↗", "Tartışma ↗"] and keyboard[0][0].url == "https://ornek.dev/m0"
    assert keyboard[1][0].callback_data == f"r:{must[0]}"
    assert [b.text for b in keyboard_from_json(rows[2]["keyboard"])[0]] == ["Aç ↗"]
    assert "4️⃣ 🤖 <b><a href=" in rows[4]["body"] and "5️⃣ 🤖 <b><a href=" in rows[4]["body"]
    assert [b.text for b in keyboard_from_json(rows[4]["keyboard"])[0]] == ["4", "5"]
    assert rows[5]["body"].startswith("🛠️ <b>ARAÇLAR</b>\n\n🔹 <b><a href=") and rows[5]["keyboard"] is None
    assert rows[6]["body"] == "📚 <b>Dahası var</b>\nGeri kalan 4 haber, 1 video ve 1 bülten sayısı aşağıda."
    closing = keyboard_from_json(rows[6]["keyboard"])[0]
    assert [(b.text, b.callback_data) for b in closing] == [
        ("Tümünü göster", f"all:{ctx.bulletin.id}:1"), ("Konu dışı (1)", f"off:{ctx.bulletin.id}:1")]
    # Kapanıştaki sayılar "Tümünü göster" listesinin uzunluğuna eşit.
    assert len(compose.remaining_ids(sections)) == 4 + 1 + 1
    await compose.step_compose(ctx)                     # yeniden bileşim kuyruğu çoğaltmaz
    assert len(_messages(conn, ctx.bulletin.id)) == 7


async def test_calm_day_focus_and_long_window(ctx, conn, clock):
    repo_misc.set_setting(conn, "focus_tags", ["rag"])
    focus = [add_story(ctx, 1, relevance=3, tags=["rag"], brief=False)]
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"focus": focus})
    conn.execute("UPDATE bulletins SET window_start='2026-10-02T05:00:00Z' WHERE id=?", (ctx.bulletin.id,))
    ctx.bulletin.window_start = "2026-10-02T05:00:00Z"
    await compose.step_compose(ctx)
    rows = _messages(conn, ctx.bulletin.id)
    assert [r["section"] for r in rows] == ["header", "focus"]
    assert "😌 Bugün sakin. Mutlaka okunması gereken bir şey yok." in rows[0]["body"]
    assert "📬 <b>Bültende ayrıca</b>\n🎯 Odağına uyan 1 haber" in rows[0]["body"]
    assert "🎯 Odak: RAG" in rows[0]["body"] and "Son bülten 3 gün önceydi, bu bülten 2-5 Ekim arasını kapsıyor." in rows[0]["body"]
    assert rows[1]["body"].startswith("🎯 <b>ODAĞIN</b> · <i>RAG</i>\n\n🔹 <a href=")


async def test_failed_brief_and_rerisen_note(ctx, conn):
    story = add_story(ctx, 1, brief=False)
    repo_stories.save_brief(conn, story, None, "failed")
    conn.execute("UPDATE stories SET delivered_tier='rest' WHERE id=?", (story,))
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": [story]})
    await compose.step_compose(ctx)
    body = _messages(conn, ctx.bulletin.id)[1]["body"]
    assert "Tek cümle 1.\n\n<i>Ayrıntılı özet yazılamadı.</i>" in body
    assert "<i>Dün geri kalanlar arasındaydı, bugün öne çıktı.</i>" in body


async def test_raw_bulletin_when_model_unavailable(ctx, conn):
    stories = [add_story(ctx, n, relevance=3, brief=False) for n in range(25)]
    for position, story in enumerate(stories):
        conn.execute("UPDATE stories SET popularity=?, title_tr=NULL WHERE id=?", (position % 10, story))
    video = add_story(ctx, 90, kind="video", source="yt-aiengineer", brief=False,
                      url="https://www.youtube.com/watch?v=ddddddddddd")
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"rest": [*stories, video]})
    ctx.stat(model_unavailable="anahtar yok")
    await compose.step_compose(ctx)
    rows = _messages(conn, ctx.bulletin.id)
    assert [r["section"] for r in rows] == ["raw", "closing"]
    numbered = re.findall(r"^(\d+)\. <a href", rows[0]["body"], re.M)
    assert numbered == [str(n) for n in range(1, 21)] and "Dil modeli şu an kullanılamıyor (anahtar yok)" in rows[0]["body"]
    entries = repo_bulletins.entries(conn, ctx.bulletin.id)
    assert len(entries["raw"]) == 20 and len(entries["rest"]) == 6 and video in entries["rest"]
    popular = repo_stories.get(conn, entries["raw"][0])
    assert popular["popularity"] == 9 and repo_stories.get(conn, entries["raw"][-1])["popularity"] >= 1
    assert rows[1]["body"] == "📚 <b>Dahası var</b>\nGeri kalan 5 haber ve 1 video aşağıda."
    assert repo_stories.get(conn, entries["raw"][0])["title"] in rows[0]["body"]


def test_grouping_order():
    views = [render.StoryView(id=n, title=f"h{n}", url="https://x.dev", source="s", kind=kind, category=category)
             for n, (kind, category) in enumerate([("digest", "diger"), ("video", "yapay_zeka"), ("article", "gorus"),
                                                   ("article", "guvenlik"), ("release", "yapay_zeka"),
                                                   ("article", "diger")])]
    assert [(label, [v.id for v in group]) for label, group in compose.grouped(views)] == [
        ("🤖 Yapay zekâ", [4]), ("🔐 Güvenlik", [3]), ("💬 Görüş", [2]), ("📰 Diğer", [5]), ("🎬 Videolar", [1]),
        ("📨 Bültenler", [0])]


async def test_dry_run_end_to_end_with_recorded_feeds(conn, cfg, clock, fake_llm, project):
    sync_sources(conn, cfg.sources)
    async with recorded_http(cfg) as http:
        bulletin = await run_daily(conn, cfg, dry_run=True, http=http)
    stats = bulletin.stats
    assert bulletin.stage == "composed" and bulletin.error is None and bulletin.finished_at
    assert stats["sources"] == 52 and stats["sources_ok"] == 12 and stats["items_new"] > 100
    assert stats["digest_issues"] >= 1 and stats["triaged"] > 20 and stats["triage_failed"] == 0
    assert stats["n_must"] == 3 and stats["n_skim"] == 7 and stats["briefs"] == 3
    assert any("kaynak çekilemedi" in n for n in bulletin.notices)
    sections = repo_bulletins.entries(conn, bulletin.id)
    everything = [sid for ids in sections.values() for sid in ids]
    assert len(everything) == len(set(everything)) == stats["stories"]             # her haber tam bir bölümde
    assert set(everything) == set(repo_stories.window_story_ids(conn, bulletin.window_start))
    rows = _messages(conn, bulletin.id)
    kinds = [r["section"] for r in rows]
    assert kinds[:5] == ["header", "must", "must", "must", "skim"] and kinds[-1] == "closing"
    assert all(render.visible_len(r["body"]) <= 4096 for r in rows)
    closing = rows[-1]["body"]
    counted = sum(int(n) for n in re.findall(r"(\d+) (?:haber|video|bülten sayısı)", closing))
    assert counted == len(compose.remaining_ids(sections))                          # kapanıştaki sayı = liste uzunluğu
    assert all("[sahte]" in r["body"] for r in rows if r["section"] == "must")
    path = project / "out" / "bulten-2026-10-05.html"
    assert stats["preview"] == str(path) and path.is_file()
    page = path.read_text(encoding="utf-8")
    assert page.count('class="msg"') == len(rows) and f"Tümünü göster ({counted})" in page
    assert "Kuru çalıştırma, Telegram" in page and "gönderilmedi" in page and 'class="key"' in page and "Okudum" in page
    assert page.index("Mutlaka oku") < page.index("Göz at") < page.index("Kapanış") < page.index("Tümünü göster (")
    assert conn.execute("SELECT COUNT(*) FROM stories WHERE delivered_tier IS NOT NULL").fetchone()[0] == 0

    # İkinci kuru çalıştırma: kayıt yenilenir, aynı içerikle yeni madde gelmez, değerlendirme yinelenmez.
    calls_before = len(fake_llm.calls_for("triage"))
    async with recorded_http(cfg) as http:
        second = await run_daily(conn, cfg, dry_run=True, http=http)
    assert second.stats["items_new"] == 0 and len(fake_llm.calls_for("triage")) == calls_before
    assert repo_bulletins.entries(conn, second.id) == sections
    assert conn.execute("SELECT COUNT(*) FROM bulletins").fetchone()[0] == 1

    # Gerçek model, anahtar yok: sahte sonuçlar temizlenir, ham bülten hazırlanır.
    registry.set_fake_mode(False)
    async with recorded_http(cfg) as http:
        raw = await run_daily(conn, cfg, dry_run=True, http=http)
    assert "GEMINI_API_KEY" in raw.stats["model_unavailable"]
    assert [r["section"] for r in _messages(conn, raw.id)] == ["raw", "closing"]
    assert conn.execute("SELECT COUNT(*) FROM stories WHERE fake=1 OR title_tr LIKE '[sahte]%'").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM items WHERE json_extract(extra, '$.fake') = 1").fetchone()[0] == 0
    assert "[sahte]" not in (project / "out" / "bulten-2026-10-05.html").read_text(encoding="utf-8")


def test_bulten_command(project, capsys, monkeypatch):
    assert cli.main(["bulten"]) == 1                      # belirteç yok: gönderim denenmez
    out = capsys.readouterr().out
    assert "Telegram belirteci yok" in out and "--kuru" in out
    seen = {}

    async def fake_run(conn, cfg, *, dry_run=False, **kwargs):
        seen["fake"], seen["dry"] = registry.fake_mode(), dry_run
        bulletin = repo_bulletins.create(conn, kind="daily", period_key="2026-10-05", dry_run=True,
                                         window_start=timeutil.iso(), window_end=timeutil.iso())
        repo_bulletins.update_stats(conn, bulletin, sources=47, sources_ok=45, items_scanned=118, stories=96,
                                    n_must=3, n_skim=7, n_rest=80, preview="out/bulten-2026-10-05.html")
        repo_bulletins.add_notice(conn, bulletin, "Bugün 2 kaynak çekilemedi.")
        return bulletin

    monkeypatch.setattr(run_mod, "run_daily", fake_run)
    assert cli.main(["bulten", "--kuru", "--sahte-model"]) == 0
    out = capsys.readouterr().out
    assert seen == {"fake": True, "dry": True}
    assert "45/47 kaynak çekildi, 118 madde tarandı, 96 haber." in out and "Mutlaka oku: 3, göz at: 7" in out
    assert "Not: Bugün 2 kaynak çekilemedi." in out and "Önizleme: out/bulten-2026-10-05.html" in out


def test_preview_escapes_and_lists(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    ctx = make_ctx(conn, cfg, clock, dry_run=True)
    rest = add_story(ctx, 1, relevance=2, brief=False)
    conn.execute("UPDATE stories SET title_tr='<b>kalın</b> & başlık' WHERE id=?", (rest,))
    off = add_story(ctx, 2, is_tech=False, brief=False)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"rest": [rest], "offtopic": [off]})
    repo_bulletins.replace_messages(conn, ctx.bulletin.id, [
        {"section": "closing", "body": "📚 <b>Dahası var</b>\nGeri kalan 1 haber aşağıda.",
         "keyboard": json.dumps([[{"text": "Tümünü göster", "callback_data": "all:1:1"}]])}])
    page = preview.render_preview(conn, ctx.bulletin)
    assert "&lt;b&gt;kalın&lt;/b&gt; &amp; başlık" in page and "<b>kalın</b>" not in page
    assert "Tümünü göster (1)" in page and "Konu dışı (1)" in page and 'title="all:1:1"' in page
