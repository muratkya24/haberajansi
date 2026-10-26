"""Haftanın 10'u, haftanın özeti ve karne (adım 10.2 ve 10.3)."""
import hashlib
from datetime import timedelta

import pytest

from haberajansi import timeutil
from haberajansi.bot import callbacks, commands
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_state, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.pipeline import tryit, video
from haberajansi.sources.sync import sync_sources
from haberajansi.weekly import karne, top10
from haberajansi.weekly import run as weekly_run
from tests.helpers import add_item
from tests.unit.test_scheduler import at, owner  # noqa: F401

CATEGORIES = ("yapay_zeka", "yazilim", "guvenlik", "is_dunyasi")


@pytest.fixture(autouse=True)
def local_sections(monkeypatch):
    """Bu testler haftalık kaynak çeken bölümleri (model durumu, yükselen depolar) dışarıda bırakır."""
    monkeypatch.setattr(weekly_run, "SECTION_ORDER", ("top10", "karne"))


@pytest.fixture
def week(conn, cfg, clock, fake_llm, owner):  # noqa: F811
    sync_sources(conn, cfg.sources)
    return conn


def story(conn, n, *, score, category="yapay_zeka", tags=("rag",)):
    item = add_item(conn, "simonwillison", hashlib.sha1(f"h{n}".encode()).hexdigest(), f"https://ornek.dev/{n}")
    sid = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone())
    repo_stories.save_triage(conn, sid, status="ok", is_tech=True, relevance=7, category=category, tags=list(tags),
                             title_tr=f"Haber {n}", one_liner_tr=f"Tek satır {n}.", actionable=False, fake=False)
    repo_stories.save_score(conn, sid, 0, score, {})
    return sid


def daily(conn, sections):
    """Şu anki saatte gönderilmiş günlük bülten."""
    now = timeutil.now()
    bulletin = repo_bulletins.create(conn, kind="daily", period_key=timeutil.local_date().isoformat(), dry_run=False,
                                     window_start=timeutil.iso(now - timedelta(days=1)), window_end=timeutil.iso(now))
    repo_bulletins.replace_entries(conn, bulletin.id, sections)
    repo_bulletins.update_stats(conn, bulletin, stories=sum(len(v) for v in sections.values()))
    repo_bulletins.set_stage(conn, bulletin, "sent")
    repo_bulletins.set_sent(conn, bulletin)
    return bulletin


def body(messenger, start):
    return next(m for m in messenger.sent if m.text.startswith(start))


async def test_top10_caps_category_and_marks_read(week, cfg, clock, messenger, fake_llm):
    conn = week
    at(clock, 6, 9)
    models = [story(conn, n, score=30 - n) for n in range(6)]                       # en yüksek puanlı altı haber aynı kategoride
    others = [story(conn, 10 + n, score=20 - n, category=CATEGORIES[1 + n % 3]) for n in range(9)]
    off = story(conn, 40, score=99)
    daily(conn, {"must": models[:3], "skim": models[3:], "offtopic": [off]})
    at(clock, 8, 9)
    daily(conn, {"must": others[:3], "rest": others[3:]})
    repo_state.toggle_read(conn, models[1])
    at(clock, 11, 10, 5)
    report = await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    chosen = repo_bulletins.entries(conn, report.id)["top10"]
    assert chosen == [*models[:4], *others[:6]] and off not in chosen               # aynı kategoriden en çok 4
    message = body(messenger, "<b>Haftanın 10'u</b>")
    lines = message.text.splitlines()[2:]
    assert len(lines) == 10 and lines[0].startswith('1. · 🤖 <a href="https://ornek.dev/0">Haber 0</a> <i>Yapay zekâ</i>')
    assert lines[1].startswith("2. ✓ ") and all(line.split(" ")[1] == "·" for i, line in enumerate(lines) if i != 1)
    buttons = [b for row in message.keyboard for b in row]
    assert [b.text for b in buttons] == ["1", "3", "4", "5", "6", "7", "8", "9", "10"]     # yalnızca okunmamışlar
    assert buttons[1].callback_data == f"r:{models[2]}"
    # Düğme haberi okundu işaretler ve klavye yeniden çizilir.
    await callbacks.handle(BotContext(conn=conn, cfg=cfg, messenger=messenger), buttons[1].callback_data, "cb",
                           message.message_id, message.keyboard)
    assert models[2] in repo_state.read_ids(conn, models) and "3 ✓" in [b.text for b in message.keyboard[0]]
    # Haftalık rapor haberlerin teslim bilgisini değiştirmez.
    assert conn.execute("SELECT COUNT(*) FROM stories WHERE delivered_bulletin_id=?", (report.id,)).fetchone()[0] == 0


async def test_summary_goes_into_header_and_failure_only_drops_it(week, cfg, clock, messenger, fake_llm):
    conn = week
    at(clock, 6, 9)
    daily(conn, {"must": [story(conn, n, score=30 - n) for n in range(25)]})
    at(clock, 11, 10, 5)
    for _ in range(3):
        fake_llm.script("weekly_summary", LLMError("yanıt yok"))
    report = await weekly_run.run_weekly(conn, cfg, dry_run=True)
    header = repo_bulletins.messages(conn, report.id)[0]["body"]
    assert "summary" not in report.stats and header.count("\n") == 2                 # özet paragrafı atlandı
    fake_llm.script("weekly_summary", {"ozet": "Hafta ajanlar ve yerel modellerle geçti.", "temalar": ["ajanlar"]})
    report = await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    assert messenger.sent[0].text.endswith("\n\nHafta ajanlar ve yerel modellerle geçti.")
    call = fake_llm.calls_for("weekly_summary")[-1]
    assert call.variables["haberler"].count("\n") == 19                              # en yüksek puanlı 20 haber
    assert call.variables["haberler"].startswith("- Haber 0: Tek satır 0.") and "- rag:" in call.variables["etiket_sozlugu"]


async def test_week_without_bulletins_explains_instead_of_empty_list(week, cfg, clock, messenger, fake_llm):
    at(clock, 11, 10, 5)
    await weekly_run.run_weekly(week, cfg, messenger=messenger)
    texts = [m.text for m in messenger.sent]
    assert len(texts) == 2 and "Bu hafta bülten gönderilmedi." in texts[0]
    assert texts[1] == "<b>Haftanın 10'u</b>\nBu hafta bülten gönderilmediği için liste yok."
    assert messenger.sent[1].keyboard is None and fake_llm.calls_for("weekly_summary") == []


async def test_karne_matches_hand_counted_events(week, cfg, clock, messenger, fake_llm):
    conn = week
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    # Geçen hafta: seriye sayılır, haftanın sayılarına girmez.
    at(clock, 4, 9)
    old = [story(conn, 90 + n, score=1, tags=["sektor"]) for n in range(2)]
    daily(conn, {"must": old})
    repo_state.toggle_read(conn, old[0])
    # Bu hafta üç bülten: pazartesi, salı, perşembe.
    days = {}
    for day, base in ((5, 0), (6, 10), (8, 20)):
        at(clock, day, 9)
        must = [story(conn, base + n, score=9, tags=["ajanlar", "rag"] if n == 0 else ["rag"]) for n in range(3)]
        skim = [story(conn, base + 3 + n, score=5, tags=["yerel-model"]) for n in range(4)]
        days[day] = (daily(conn, {"must": must, "skim": skim}), must, skim)
    at(clock, 5, 20)
    for sid in days[5][1]:                                           # pazartesi: üç mutlaka oku da okundu
        repo_state.toggle_read(conn, sid)
    repo_state.toggle_read(conn, days[5][2][0])
    await callbacks.handle(ctx, f"v:{days[5][1][0]}:1", "cb", None)
    at(clock, 6, 20)
    repo_state.toggle_read(conn, days[6][1][0])                      # salı: bir mutlaka oku, bir göz at
    repo_state.toggle_read(conn, days[6][2][0])
    repo_state.toggle_read(conn, days[6][2][1])
    repo_state.toggle_read(conn, days[6][2][1])                      # geri alındı: sayılmaz
    await callbacks.handle(ctx, f"v:{days[6][1][1]}:-1", "cb", None)
    await callbacks.handle(ctx, f"v:{days[6][1][2]}:1", "cb", None)
    await callbacks.handle(ctx, f"v:{days[6][1][2]}:1", "cb", None)   # oy geri alındı: sayılmaz
    # Görev ve video: biri yapıldı, biri geçildi; bir video izlendi.
    for n, code in ((0, "d"), (1, "s")):
        cur = conn.execute("INSERT INTO try_tasks(story_id, bulletin_id, created_at, payload) VALUES(?, ?, ?, '{}')",
                           (days[6][1][n], days[6][0].id, timeutil.iso()))
        tryit.decide(conn, cur.lastrowid, code)
    item = add_item(conn, "yt-aiengineer", "Video", "https://www.youtube.com/watch?v=aaaaaaaaaaa", kind="video")
    conn.execute("INSERT INTO video_notes(item_id, transcript_status, updated_at) VALUES(?, 'none', ?)", (item, timeutil.iso()))
    video.toggle_watched(conn, item)
    at(clock, 11, 10, 5)                                             # çarşamba, cuma, cumartesi, pazar: bülten yok, okuma yok
    result = karne.compute(conn, timeutil.iso(timeutil.week_start()), timeutil.iso())
    assert result == karne.Karne(bulletins=3, days=7, must=(4, 9), skim=(2, 12), videos=1, tasks=1, votes=2,
                                 top_tags=["rag", "ajanlar", "yerel-model"], streak=0)
    # Olay kayıtlarıyla tutarlılık: okundu eksi geri alındı, yapılan görev, izlenen video.
    count = lambda kind: conn.execute("SELECT COUNT(*) FROM events WHERE type=? AND at >= ?",  # noqa: E731
                                      (kind, timeutil.iso(timeutil.week_start()))).fetchone()[0]
    assert count("read") - count("unread") == result.must[0] + result.skim[0]
    assert count("try_done") == result.tasks and count("watched") == result.videos
    await weekly_run.run_weekly(conn, cfg, messenger=messenger)
    assert body(messenger, "<b>Karnen</b>").text == (
        "<b>Karnen</b>\nBülten: 3 / 7 gün\nMutlaka oku: 4 / 9 okundu\nGöz at: 2 / 12 okundu\n"
        "Video: 1 izlendi · Görev: 1 yapıldı · Oy: 2\nEn çok okuduğun: #rag, #ajanlar, #yerel-model\nSeri: 0 gün")
    # Seri: ardışık günlerde en az bir mutlaka oku. Salı akşamı bakılınca 4, 5 ve 6 Ekim: 3 gün.
    at(clock, 6, 21)
    assert karne.compute(conn, timeutil.iso(timeutil.week_start()), timeutil.iso()).streak == 3
    assert karne.compute(conn, timeutil.iso(timeutil.week_start()), timeutil.iso()).days == 2
    await commands.dispatch(ctx, "bugun")                            # /bugun aynı yardımcıları kullanır
    today = messenger.sent[-1].text
    assert "Mutlaka oku: 1 / 3 okundu" in today and "Göz at: 1 / 4 okundu" in today
    assert "Görev: geçildi" in today and "Seri: 3 gün" in today


async def test_no_karne_message_without_bulletins(week, cfg, clock, messenger):
    at(clock, 11, 10, 5)
    await weekly_run.run_weekly(week, cfg, messenger=messenger)
    assert not [m for m in messenger.sent if m.text.startswith("<b>Karnen</b>")]


def test_select_is_stable(week):
    rows = [story(week, n, score=5, category=CATEGORIES[n % 2]) for n in range(12)]
    ranked = top10.ranked(week, rows)
    assert top10.select(ranked, 10, 4) == [r for r in rows if True][:8]             # iki kategori × 4
