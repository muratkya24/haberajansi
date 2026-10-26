"""Kaynak raporu: öneri akışı ve kaynak yaşam döngüsü (adım 11.3)."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from haberajansi import timeutil
from haberajansi.bot import callbacks
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_discovery, repo_sources, repo_state, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.pipeline import score
from haberajansi.sources.autodiscover import Resolved
from haberajansi.sources.sync import sync_sources
from haberajansi.weekly import discovery
from haberajansi.weekly import run as weekly_run
from tests.conftest import fixture_bytes
from tests.helpers import add_item
from tests.unit.test_autodiscover import web  # noqa: F401
from tests.unit.test_discovery import mention
from tests.unit.test_scheduler import at, owner  # noqa: F401

FEED = fixture_bytes("feed_simonwillison.xml")
IST = ZoneInfo("Europe/Istanbul")


@pytest.fixture
def env(conn, cfg, clock, owner, fake_llm, monkeypatch, web, messenger):  # noqa: F811
    sync_sources(conn, cfg.sources)
    monkeypatch.setattr(weekly_run, "SECTION_ORDER", ("discovery",))
    at(clock, 1, 9)
    return BotContext(conn=conn, cfg=cfg, messenger=messenger)


def fresh(conn):
    """Kayıtlı kaynaklar yeni içerik vermiş sayılır (sessiz kaynak bölümü testi karıştırmasın)."""
    conn.execute("UPDATE sources SET last_item_at=?", (timeutil.iso(),))


async def report(env, web, when: datetime):  # noqa: F811
    """Verilen anda (İstanbul) haftalık raporu çalıştırır; o raporun mesajlarını döndürür."""
    timeutil.set_clock(lambda: when.astimezone(ZoneInfo("UTC")))
    before = len(env.messenger.sent)
    result = await weekly_run.run_weekly(env.conn, env.cfg, messenger=env.messenger, http=web)
    assert result.stage == "sent", result.error
    return env.messenger.sent[before:]


def sunday(day: int, month: int = 10) -> datetime:
    return datetime(2026, month, day, 10, 5, tzinfo=IST)


async def press(env, message, data):
    await callbacks.handle(env, data, "cb", message.message_id, message.keyboard)
    return env.messenger.answers[-1][1]


def labels(message):
    return [b.text for row in (message.keyboard or []) for b in row]


async def test_candidates_are_suggested_and_added_only_on_approval(env, conn, cfg, clock, web, fake_llm):  # noqa: F811
    for day in (3, 10, 17):
        mention(conn, clock, day, "akisli.example", points=200)
        mention(conn, clock, day, "akissiz.example", strength=0.5)
        mention(conn, clock, day, "ucuncu.example", strength=0.5, via="reddit-localllama", signal="reddit")
    fresh(conn)
    web.pages["https://akisli.example/"] = '<link rel="alternate" type="application/rss+xml" href="/feed">'
    web.pages["https://akisli.example/feed"] = FEED
    web.pages["https://akissiz.example/"] = "<html><body>akış yok</body></html>"
    web.pages["https://ucuncu.example/"] = '<link rel="alternate" type="application/atom+xml" href="/atom.xml">'
    web.pages["https://ucuncu.example/atom.xml"] = FEED
    ids = {key: repo_discovery.upsert_candidate(conn, key, "web") for key in ("akisli.example", "akissiz.example")}
    fake_llm.script("candidate_note", {"items": [{"id": ids["akisli.example"], "not_tr": "Yerel modeller üzerine yazıyor."},
                                                 {"id": 999, "not_tr": "Girdide olmayan kimlik."},
                                                 {"id": ids["akissiz.example"], "not_tr": None}]})
    sources_before = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    header, summary, first, second, third = await report(env, web, sunday(25))
    assert summary.text == "<b>Kaynak raporu</b>\nTakip edilen: 55 ana, 0 deneme" and summary.keyboard is None
    assert first.text == (
        '<b>Yeni kaynak önerisi</b>\n<b><a href="https://akisli.example">akisli.example</a></b>\n'
        "Yerel modeller üzerine yazıyor.\n"
        "Kanıt: son 4 haftada 3 farklı günde anıldı: Hacker News'te 3 kez (toplam 600 puan).\n"
        'Örnek: <a href="' + first.text.split('Örnek: <a href="')[1])
    assert labels(first) == ["Ekle (deneme)", "Geç", "Bir daha sorma"]
    assert "akissiz.example" in second.text and "Akışını bulamadım, takip edilemiyor." in second.text
    assert labels(second) == ["Geç", "Bir daha sorma"] and "Yerel modeller" not in second.text
    assert "r/LocalLLaMA'da 3 kez" in third.text and labels(third) == ["Ekle (deneme)", "Geç", "Bir daha sorma"]
    # Onay olmadan hiçbir kaynak eklenmez.
    assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == sources_before
    assert [r["status"] for r in conn.execute("SELECT status FROM candidates ORDER BY id")] == ["suggested", "no_feed",
                                                                                                "suggested"]
    # Ekle: deneme durumunda, 21 günlük süreyle.
    assert await press(env, first, f"c:{ids['akisli.example']}:a") == "Kaydedildi"
    source = repo_sources.get_by_key(conn, "akisli-example")
    assert (source.status, source.added_by, source.kind, source.category) == ("trial", "discovery", "rss", "blog")
    assert source.url == "https://akisli.example/feed" and source.name == "Simon Willison's Weblog"
    assert timeutil.parse_iso(source.trial_until) == clock_now() + timedelta(days=21)
    assert first.text.endswith("\n\nEklendi, 21 gün deneme süresinde.") and first.keyboard is None
    stored = repo_bulletins.message_by_telegram_id(conn, first.message_id)
    assert stored["keyboard"] is None and stored["body"] == first.text       # yeniden gönderimde düğmesiz gider
    # İkinci basış geçersizdir; kaynak çoğalmaz.
    assert await press(env, first, f"c:{ids['akisli.example']}:a") == "Bu düğme artık geçerli değil."
    assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == sources_before + 1
    # Akışı bulunamayan aday düğme verisi elle gönderilse de eklenmez.
    await press(env, second, f"c:{ids['akissiz.example']}:a")
    assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == sources_before + 1
    # Geç: 28 gün ertelenir. Bir daha sorma: kalıcıdır.
    await press(env, second, f"c:{ids['akissiz.example']}:s")
    skipped = repo_discovery.candidate(conn, ids["akissiz.example"])
    assert skipped["status"] == "skipped" and timeutil.parse_iso(skipped["snooze_until"]) == clock_now() + timedelta(days=28)
    assert second.text.endswith("Geçildi. 28 gün yeniden önerilmeyecek.")
    third_id = repo_discovery.candidate_by_key(conn, "ucuncu.example")["id"]
    await press(env, third, f"c:{third_id}:n")
    assert repo_discovery.candidate(conn, third_id)["status"] == "never" and third.text.endswith("Bir daha sorulmayacak.")
    decisions = [r["data"] for r in conn.execute("SELECT data FROM events WHERE type='candidate_decision' ORDER BY id")]
    assert [d.split('"decision": "')[1].split('"')[0] for d in decisions] == ["accepted", "skipped", "never"]
    # Anmalar sürse de: eklenen ve reddedilen dönmez; ertelenen 28 gün dolunca yeniden önerilir.
    for when in (datetime(2026, 10, 28, 9, tzinfo=IST), datetime(2026, 11, 5, 9, tzinfo=IST), datetime(2026, 11, 12, 9, tzinfo=IST),
                 datetime(2026, 11, 19, 9, tzinfo=IST)):
        timeutil.set_clock(lambda when=when: when.astimezone(ZoneInfo("UTC")))
        for site in ("akisli.example", "akissiz.example", "ucuncu.example"):
            add_mention(conn, site)
    fresh(conn)
    # 15 Kasım: öneri yok; eklenen kaynağın 21 günlük denemesi doldu, sorusu çıkar.
    sent = await report(env, web, sunday(15, 11))
    assert [m.text.splitlines()[0] for m in sent[2:]] == ["<b>Deneme süresi doldu: Simon Willison's Weblog</b>"]
    again = await report(env, web, sunday(22, 11))
    assert [m.text.splitlines()[0] for m in again[2:]] == ["<b>Yeni kaynak önerisi</b>",
                                                           "<b>Deneme süresi doldu: Simon Willison's Weblog</b>"]
    assert "akissiz.example" in again[2].text


def clock_now():
    return timeutil.now()


def add_mention(conn, site, n=[1000]):
    n[0] += 1
    repo_discovery.add_mention(conn, site_key=site, site_kind="web", url=f"https://{site}/y-{n[0]}", title="Yazı",
                               via_source_id=repo_sources.get_by_key(conn, "hackernews").id, signal="hn",
                               strength=1.0, item_id=None)


async def test_collecting_note_no_candidates_and_model_failure(env, conn, cfg, clock, web, fake_llm):  # noqa: F811
    for day in (3, 6, 9):
        mention(conn, clock, day, "erken.example")
    fresh(conn)
    _, summary = await report(env, web, sunday(11))
    assert summary.text.endswith("Yeni kaynak önerisi için veri birikiyor (8 gün oldu, en az 21 gün gerekiyor).")
    assert web.seen == [] and fake_llm.calls_for("candidate_note") == []
    # Veri yeterli, model yanıt vermiyor: öneri açıklamasız gösterilir.
    web.pages["https://erken.example/feed"] = FEED
    for _ in range(4):
        fake_llm.script("candidate_note", LLMError("yanıt yok"))
    _, summary, suggestion = await report(env, web, sunday(25))
    assert "veri birikiyor" not in summary.text
    assert suggestion.text.splitlines()[2].startswith("Kanıt: son 4 haftada 3 farklı günde")
    # Koşulu sağlayan site kalmayınca özet bunu söyler.
    fresh(conn)
    _, summary = await report(env, web, sunday(29, 11))
    assert summary.text.endswith("Bu hafta önerilecek yeni kaynak çıkmadı.")


def trial_source(conn, cfg, name, site):
    return discovery.add_source(conn, cfg, Resolved(kind="rss", category="blog", url=f"https://{site}/feed", name=name,
                                                    site_key=site, home_url=f"https://{site}"), added_by="user")


def deliver(conn, source, title, tier, vote=0):
    item = add_item(conn, source.key, title)
    story = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone())
    conn.execute("UPDATE stories SET delivered_tier=? WHERE id=?", (tier, story))
    if vote:
        repo_state.set_vote(conn, story, vote)
    return story


async def test_trial_evaluation_buttons_and_auto_rule(env, conn, cfg, clock, web):  # noqa: F811
    at(clock, 4, 9)
    good, empty, kept, dropped = (trial_source(conn, cfg, name, site) for name, site in (
        ("İyi Blog", "iyi.example"), ("Boş Blog", "bos.example"), ("Sevilen Blog", "sevilen.example"),
        ("Çıkan Blog", "cikan.example")))
    assert timeutil.parse_iso(good.trial_until) == clock.now() + timedelta(days=21) and good.status == "trial"
    for n in range(9):
        add_item(conn, good.key, f"İyi yazı {n}")
    deliver(conn, good, "Önemli 1", "must", vote=1)
    deliver(conn, good, "Önemli 2", "must", vote=1)
    deliver(conn, good, "Göz at 1", "skim", vote=-1)
    deliver(conn, good, "Geride", "rest")
    add_item(conn, empty.key, "Sıradan yazı")
    # Süre dolmadan soru çıkmaz.
    fresh(conn)
    assert len(await report(env, web, sunday(18))) == 2
    fresh(conn)
    sent = await report(env, web, sunday(25))
    assert [m.text.splitlines()[0] for m in sent[2:]] == [f"<b>Deneme süresi doldu: {n}</b>" for n in (
        "İyi Blog", "Boş Blog", "Sevilen Blog", "Çıkan Blog")]
    assert sent[1].text == ("<b>Kaynak raporu</b>\nTakip edilen: 55 ana, 4 deneme\n"
                            "Yeni kaynak önerisi için veri birikiyor (0 gün oldu, en az 21 gün gerekiyor).")
    assert sent[2].text.splitlines()[1] == "21 günde 13 yazı. 2'si mutlaka oku, 1'i göz at oldu. Oyların: 2 olumlu, 1 olumsuz."
    assert sent[3].text.splitlines()[1] == "21 günde 1 yazı. Üst kademeye giren haberi olmadı. Oyların: 0 olumlu, 0 olumsuz."
    assert sent[4].text.splitlines()[1] == "21 günde hiç yazı gelmedi. Oyların: 0 olumlu, 0 olumsuz."
    assert labels(sent[2]) == ["Kalıcı yap", "Çıkar"]
    # Düğmeler: kalıcı yap ve çıkar.
    assert await press(env, sent[4], f"s:{kept.id}:k") == "Kaydedildi"
    assert (repo_sources.get(conn, kept.id).status, repo_sources.get(conn, kept.id).trial_until) == ("active", None)
    assert sent[4].text.endswith("\n\nKalıcı kaynaklara eklendi.") and sent[4].keyboard is None
    await press(env, sent[5], f"s:{dropped.id}:x")
    assert repo_sources.get(conn, dropped.id).status == "removed" and sent[5].text.endswith("Arşivdeki haberleri duruyor.")
    assert await press(env, sent[5], f"s:{dropped.id}:k") == "Bu düğme artık geçerli değil."
    assert repo_sources.get(conn, dropped.id).status == "removed"
    # Bir hafta sonra yanıtsız kalanlar yeniden sorulur; iki hafta dolunca kural uygulanır.
    fresh(conn)
    sent = await report(env, web, sunday(1, 11))
    assert [m.text.splitlines()[0] for m in sent[2:]] == ["<b>Deneme süresi doldu: İyi Blog</b>", "<b>Deneme süresi doldu: Boş Blog</b>"]
    assert repo_sources.get(conn, good.id).status == "trial"
    fresh(conn)
    sent = await report(env, web, sunday(8, 11))
    assert [m.text for m in sent[2:]] == [
        "<b>İyi Blog kalıcı kaynaklara eklendi.</b>\nDeneme sorusu 2 hafta yanıtsız kaldı; 3 haberi üst kademeye "
        "girdiği için kalıcı yaptım.",
        "<b>Boş Blog duraklatıldı.</b>\nDeneme sorusu 2 hafta yanıtsız kaldı; hiçbir haberi üst kademeye girmediği "
        "için duraklattım. /kaynak_ekle ile yeniden açabilirsin."]
    assert all(m.keyboard is None for m in sent[2:])
    assert (repo_sources.get(conn, good.id).status, repo_sources.get(conn, empty.id).status) == ("active", "paused")
    assert sent[1].text.startswith("<b>Kaynak raporu</b>\nTakip edilen: 57 ana, 0 deneme")
    # Sonraki raporda bir daha bildirilmez.
    fresh(conn)
    assert len(await report(env, web, sunday(15, 11))) == 2
    decisions = [r[0] for r in conn.execute("SELECT json_extract(data, '$.decision') FROM events WHERE type='source_decision' ORDER BY id")]
    assert decisions == ["k", "x", "auto_keep", "auto_pause"]


async def test_trial_source_weight_is_slightly_lower(env, conn, cfg):
    source = trial_source(conn, cfg, "Deneme Blog", "deneme.example")
    story_id = deliver(conn, source, "Bir yazı", None)

    def source_part():
        story = repo_stories.get(conn, story_id)
        return score.score_story(story, repo_stories.items_of(conn, story_id), cfg.settings.scoring, focus_tags=[],
                                 weights={})[2]["source"]

    assert source_part() == -0.5                               # (1,0 − 0,1 − 1,0) × 5
    repo_sources.set_status(conn, source.id, "active")
    assert source_part() == 0.0


async def test_quiet_and_broken_sources(env, conn, cfg, clock, web):  # noqa: F811
    fresh(conn)
    old = timeutil.iso(sunday(25).astimezone(ZoneInfo("UTC")) - timedelta(days=46))

    def silence(key):
        conn.execute("UPDATE sources SET last_item_at=?, added_at=? WHERE key=?", (old, old, key))
        return repo_sources.get_by_key(conn, key)

    quiet, sparse, weekly = silence("simonwillison"), silence("eugeneyan"), silence("github-trending")
    recent = silence("latentspace")
    add_item(conn, "latentspace", "Tarihsiz ama yeni çekilmiş yazı")                # tarihi olmayan akış: çekilme anı sayılır
    conn.execute("UPDATE sources SET fail_streak_days=9, last_error='HTTP 404' WHERE key='openai-news'")
    conn.execute("UPDATE sources SET fail_streak_days=6 WHERE key='huggingface-blog'")
    conn.execute("UPDATE sources SET fail_streak_days=30, status='paused' WHERE key='webrazzi-yz'")
    broken = repo_sources.get_by_key(conn, "openai-news")
    assert sparse.options.get("sparse") is True and weekly.schedule == "weekly" and recent.kind == "rss"
    sent = await report(env, web, sunday(25))
    texts = sorted(m.text for m in sent[2:])
    assert texts == ["<b>Kaynak sessiz: Simon Willison</b>\n46 gündür yeni yazı yok.",
                     "<b>Kaynak yanıt vermiyor: OpenAI</b>\n9 gündür çekilemiyor (HTTP 404)."]
    by_text = {m.text.split(":")[0]: m for m in sent[2:]}
    quiet_msg, broken_msg = by_text["<b>Kaynak sessiz"], by_text["<b>Kaynak yanıt vermiyor"]
    assert labels(quiet_msg) == ["Duraklat", "Kalsın"]
    # Kalsın: kaynak çekilmeye devam eder, 28 gün yeniden sorulmaz. Duraklat: çekilmez.
    await press(env, quiet_msg, f"s:{quiet.id}:o")
    assert repo_sources.get(conn, quiet.id).status == "active" and quiet_msg.text.endswith("Kalsın. 28 gün yeniden sorulmayacak.")
    await press(env, broken_msg, f"s:{broken.id}:p")
    assert repo_sources.get(conn, broken.id).status == "paused" and broken_msg.keyboard is None
    assert await press(env, broken_msg, f"s:{broken.id}:p") == "Bu düğme artık geçerli değil."
    for day, expected in ((1, 0), (8, 0), (15, 0), (29, 1)):
        conn.execute("UPDATE sources SET last_item_at=? WHERE key NOT IN ('simonwillison', 'eugeneyan')",
                     (timeutil.iso(sunday(day, 11).astimezone(ZoneInfo("UTC"))),))
        sent = await report(env, web, sunday(day, 11))
        assert len(sent) - 2 == expected, day
    assert sent[2].text == "<b>Kaynak sessiz: Simon Willison</b>\n81 gündür yeni yazı yok."


async def test_dry_run_changes_nothing(env, conn, cfg, clock, web):  # noqa: F811
    for day in (3, 10, 17):
        mention(conn, clock, day, "akisli.example")
    web.pages["https://akisli.example/feed"] = FEED
    at(clock, 1, 12)
    source = trial_source(conn, cfg, "Deneme Blog", "deneme.example")
    fresh(conn)
    timeutil.set_clock(lambda: sunday(25).astimezone(ZoneInfo("UTC")))
    for _ in range(4):                                     # dört kuru çalıştırma: kural uygulanmaz, erteleme yazılmaz
        result = await weekly_run.run_weekly(conn, cfg, dry_run=True, http=web)
    sections = [m["section"] for m in repo_bulletins.messages(conn, result.id)]
    assert sections == ["header", "discovery", "candidate", "trial"]
    row = repo_discovery.candidate_by_key(conn, "akisli.example")
    assert (row["status"], row["snooze_until"], row["suggested_at"]) == ("new", None, None)
    assert repo_sources.get(conn, source.id).status == "trial"
    assert conn.execute("SELECT COUNT(*) FROM events WHERE type IN ('source_ask', 'source_decision')").fetchone()[0] == 0
    assert len(await report(env, web, sunday(25))) == 4     # gerçek rapor aynı öneriyi ve soruyu gönderir


async def test_summary_lists_top_contributors_of_the_week(env, conn, cfg, clock, web):  # noqa: F811
    from tests.unit.test_bot_commands import _sent_bulletin

    at(clock, 22, 9)
    bulletin, stories = _sent_bulletin(conn, must=2, skim=3)
    other = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (
        add_item(conn, "openai-news", "Resmî duyuru"),)).fetchone())
    rest = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (
        add_item(conn, "latentspace", "Geri kalanda bir yazı"),)).fetchone())
    repo_bulletins.replace_entries(conn, bulletin.id, {"must": [*stories[:2], other], "skim": stories[2:], "rest": [rest]})
    fresh(conn)
    _, summary = await report(env, web, sunday(25))
    assert summary.text.splitlines()[:3] == ["<b>Kaynak raporu</b>", "Takip edilen: 55 ana, 0 deneme",
                                             "Bu hafta en çok katkı verenler: Simon Willison (5), OpenAI (1)"]
