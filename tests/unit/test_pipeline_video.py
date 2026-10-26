import json

import pytest

from haberajansi.db import repo_items
from haberajansi.pipeline import cluster, video
from haberajansi.pipeline.video import Snippet, Transcript
from haberajansi.sources.sync import sync_sources
from tests.conftest import fixture_text
from tests.helpers import add_item, make_ctx


def recorded() -> Transcript:
    data = json.loads(fixture_text("youtube_transcript.json"))
    return Transcript(data["language_code"], [Snippet(s["start"], s["text"]) for s in data["snippets"]])


def long_transcript(minutes: int) -> Transcript:
    return Transcript("en", [Snippet(float(t), f"cümle {t}") for t in range(0, minutes * 60, 10)])


class Fetcher:
    """Sahte altyazı çekici: istekleri kaydeder, sıradaki yanıtı döndürür ya da hatayı fırlatır."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def __call__(self, video_id, languages):
        self.calls.append((video_id, tuple(languages)))
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def add_video(ctx, n, **fields):
    vid = f"video{n:06d}"[:11].ljust(11, "x")
    item = add_item(ctx.conn, "yt-aiengineer", f"Video başlığı {n} {vid}", f"https://www.youtube.com/watch?v={vid}",
                    kind="video", snippet=f"Video {n} açıklaması.", video_id=vid, **fields)
    cluster.attach_items(ctx)
    return ctx.conn.execute("SELECT i.*, s.name AS source_name FROM items i JOIN sources s ON s.id=i.source_id "
                            "WHERE i.id=?", (item,)).fetchone()


def test_chunks_have_increasing_stamps_about_thirty_seconds_apart():
    lines = video.chunk(recorded().snippets)
    starts = [start for start, _ in lines]
    assert starts == sorted(set(starts)) and starts[0] == 13 and len(lines) > 20
    assert all(b - a >= 30 for a, b in zip(starts, starts[1:]))
    assert max(b - a for a, b in zip(starts, starts[1:])) < 45
    text = video.format_lines(lines, 40000)
    assert text.splitlines()[0].startswith("[sn=13] Okay. Hey everybody.") and video.stamps_of(text) == starts
    short = video.format_lines(lines, 1500)
    assert len(short) <= 1500 and short.splitlines()[-1] in text.splitlines()       # satır ortasından kesilmez


async def test_transcript_is_saved_once(ctx, conn):
    fetcher = Fetcher(recorded())
    video.set_fetcher(fetcher)
    item = add_video(ctx, 1)
    note = await video.load_transcript(ctx, item)
    assert (note["transcript_status"], note["transcript_lang"]) == ("ok", "en")
    assert note["transcript"].startswith("[sn=13] ") and fetcher.calls == [(item["extra"] and "video000001", ("tr", "en"))]
    extra = repo_items.extra_of(repo_items.get(conn, item["id"]))
    assert extra["duration_s"] == 906 and extra["transcript_minutes"] is None
    again = await video.load_transcript(ctx, item)
    assert again["transcript"] == note["transcript"] and len(fetcher.calls) == 1


async def test_long_video_keeps_first_sixty_minutes(ctx, conn):
    video.set_fetcher(Fetcher(long_transcript(95)))
    item = add_video(ctx, 1)
    note = await video.load_transcript(ctx, item)
    stamps = video.stamps_of(note["transcript"])
    assert stamps[0] == 0 and 3540 <= stamps[-1] < 3600
    extra = repo_items.extra_of(repo_items.get(conn, item["id"]))
    assert extra["duration_s"] == 95 * 60 - 10 and extra["transcript_minutes"] == 60
    video.set_fetcher(Fetcher(long_transcript(89)))                    # 90 dakikadan kısa: tamamı kalır
    other = await video.load_transcript(ctx, add_video(ctx, 2))
    assert video.stamps_of(other["transcript"])[-1] > 5300


async def test_blocked_and_missing_are_recorded_and_pipeline_goes_on(ctx, conn):
    fetcher = Fetcher(video.TranscriptBlocked("IpBlocked"), video.TranscriptMissing("NoTranscriptFound"))
    video.set_fetcher(fetcher)
    blocked = await video.load_transcript(ctx, add_video(ctx, 1))
    assert blocked["transcript_status"] == "blocked" and blocked["transcript"] is None
    missing = await video.load_transcript(ctx, add_video(ctx, 2))
    assert missing["transcript_status"] == "none"


async def test_unexpected_error_is_recorded(ctx, conn):
    video.set_fetcher(Fetcher(RuntimeError("bozuk yanıt")))
    assert (await video.load_transcript(ctx, add_video(ctx, 1)))["transcript_status"] == "error"


async def test_third_request_of_the_day_is_not_made(ctx, conn, clock):
    fetcher = Fetcher(recorded())
    video.set_fetcher(fetcher)
    items = [add_video(ctx, n) for n in range(1, 5)]
    notes = [await video.load_transcript(ctx, item) for item in items[:3]]
    assert [n is not None for n in notes] == [True, True, False] and len(fetcher.calls) == 2
    assert video.requests_today(conn) == 2 and video.note_of(conn, items[2]["id"]) is None
    clock.advance(days=1)                                              # ertesi gün sayaç sıfırlanır
    assert await video.load_transcript(ctx, items[3]) is not None and len(fetcher.calls) == 3


# --- Video özeti ve günün videosu (adım 9.2) ---

from haberajansi.bot import callbacks, render  # noqa: E402
from haberajansi.bot.context import BotContext  # noqa: E402
from haberajansi.db import repo_bulletins, repo_stories  # noqa: E402
from haberajansi.llm.base import LLMError  # noqa: E402
from haberajansi.pipeline import brief, compose  # noqa: E402
from tests.helpers import story_of  # noqa: E402


def rated_video(ctx, n, *, relevance=8, score=10.0):
    """Değerlendirilmiş ve bültenin "geri kalan" bölümüne yerleşmiş video; (haber, madde) döndürür."""
    item = add_video(ctx, n)
    story = story_of(ctx.conn, item["id"])
    repo_stories.save_triage(ctx.conn, story, status="ok", is_tech=True, relevance=relevance, category="uygulama",
                             tags=[], title_tr=f"Video {n}", one_liner_tr="Tek cümle.", actionable=False, fake=False)
    repo_stories.save_score(ctx.conn, story, 0, score, {})
    sections = repo_bulletins.entries(ctx.conn, ctx.bulletin.id)
    sections.setdefault("rest", []).append(story)
    repo_bulletins.replace_entries(ctx.conn, ctx.bulletin.id, sections)
    return story, item


def answer(**overrides):
    base = {"izlemeye_deger": "evet", "ozet": "Videonun özeti.", "ogreneceklerin": ["Bir", "İki", "Üç"],
            "seviye": "orta", "en_iyi_bolum": {"saniye": 300, "neden": "Asıl konu burada."},
            "bolumler": [{"saniye": 0, "baslik": "Giriş"}, {"saniye": 610, "baslik": "Ölçüm"}]}
    return {**base, **overrides}


async def test_low_relevance_video_is_not_recommended(ctx, conn, fake_llm):
    low, _ = rated_video(ctx, 1, relevance=5, score=50)
    assert await video.pick_daily(ctx) is None and fake_llm.calls_for("video") == []
    assert repo_bulletins.entries(conn, ctx.bulletin.id) == {"rest": [low]}        # listede kalır
    good, _ = rated_video(ctx, 2, relevance=6, score=1)
    ctx.bulletin.stats.pop("video_checked")
    assert await video.pick_daily(ctx) == good


async def test_best_video_is_recommended_and_seconds_are_snapped(ctx, conn, cfg, fake_llm):
    video.set_fetcher(Fetcher(recorded()))
    lower, _ = rated_video(ctx, 1, score=5)
    best, item = rated_video(ctx, 2, score=9)
    fake_llm.script("video", answer())                                 # 300 ve 610 dökümde yok
    await brief.step_enrich(ctx)
    assert repo_bulletins.entries(conn, ctx.bulletin.id) == {"rest": [lower], "video": [best]}
    note = video.note_of(conn, item["id"])
    summary = json.loads(note["summary"])
    stamps = video.stamps_of(note["transcript"])
    assert note["recommended_bulletin_id"] == ctx.bulletin.id
    assert summary["en_iyi_bolum"]["saniye"] in stamps and abs(summary["en_iyi_bolum"]["saniye"] - 300) < 30
    assert [c["saniye"] in stamps for c in summary["bolumler"]] == [True, True] and summary["bolumler"][0]["saniye"] == 13
    call = fake_llm.calls_for("video")[0]
    assert call.variables["dokum_durumu"] == "zaman damgalı tam döküm" and call.variables["dokum"].startswith("[sn=13]")
    messages = compose.build_messages(conn, cfg, ctx.bulletin)
    assert [m["section"] for m in messages] == ["header", "video", "closing"]
    body = messages[1]["body"]
    best_second = summary["en_iyi_bolum"]["saniye"]
    assert f'<b>Şuradan izle:</b> <a href="https://youtu.be/{item["url"][-11:]}?t={best_second}">' in body
    assert "AI Engineer · 15 dk · Seviye: orta" in body and "<b>Bölümler</b>\n00:13 Giriş" in body
    assert f"w:{item['id']}" in messages[1]["keyboard"] and messages[1]["ref_id"] == best
    assert messages[2]["body"] == "📚 <b>Dahası var</b>\nGeri kalan 1 video aşağıda."         # önerilen video listede yinelenmez
    await brief.step_enrich(ctx)                                        # yeniden çalıştırma yeniden sormaz
    assert len(fake_llm.calls_for("video")) == 1


async def test_recommended_video_is_not_recommended_next_day(ctx, conn, cfg, clock, fake_llm):
    story, item = rated_video(ctx, 1)
    assert await video.pick_daily(ctx) == story
    conn.execute("UPDATE bulletins SET stage='sent', period_key='onceki' WHERE id=?", (ctx.bulletin.id,))
    clock.advance(days=1)
    later = make_ctx(conn, cfg, clock)
    repo_bulletins.replace_entries(conn, later.bulletin.id, {"rest": [story]})    # video yeniden pencereye girdi
    assert await video.pick_daily(later) is None and len(fake_llm.calls_for("video")) == 1
    assert video.note_of(conn, item["id"])["recommended_bulletin_id"] == ctx.bulletin.id


async def test_not_worth_tries_next_best_once(ctx, conn, fake_llm):
    stories = [rated_video(ctx, n, score=10 - n)[0] for n in range(1, 4)]
    fake_llm.script("video", answer(izlemeye_deger="hayir"))
    assert await video.pick_daily(ctx) == stories[1] and len(fake_llm.calls_for("video")) == 2
    assert repo_bulletins.entries(conn, ctx.bulletin.id) == {"rest": [stories[0], stories[2]], "video": [stories[1]]}


async def test_two_not_worth_answers_mean_no_video_today(ctx, conn, fake_llm):
    stories = [rated_video(ctx, n, score=10 - n)[0] for n in range(1, 4)]
    fake_llm.script("video", answer(izlemeye_deger="hayir"))
    fake_llm.script("video", answer(izlemeye_deger="hayir"))
    assert await video.pick_daily(ctx) is None
    assert len(fake_llm.calls_for("video")) == 2                        # üçüncü video denenmez
    assert repo_bulletins.entries(conn, ctx.bulletin.id) == {"rest": stories}      # hepsi listede kalır
    assert await video.pick_daily(ctx) is None and len(fake_llm.calls_for("video")) == 2


async def test_video_without_transcript_has_no_minute_line(ctx, conn, cfg, fake_llm):
    video.set_fetcher(Fetcher(video.TranscriptBlocked("IpBlocked")))
    story, item = rated_video(ctx, 1)
    fake_llm.script("video", answer())                                  # model yine de saniye döndürdü
    await brief.step_enrich(ctx)
    summary = json.loads(video.note_of(conn, item["id"])["summary"])
    assert summary["en_iyi_bolum"] is None and summary["bolumler"] == [] and summary["has_transcript"] is False
    call = fake_llm.calls_for("video")[0]
    assert call.variables["dokum_durumu"] == "döküm yok, yalnızca video açıklaması"
    assert call.variables["dokum"] == "Video 1 açıklaması."
    body = compose.build_messages(conn, cfg, ctx.bulletin)[1]["body"]
    assert "Şuradan izle" not in body and "Bölümler" not in body and f"<i>{render.NO_TRANSCRIPT_NOTE}</i>" in body


async def test_long_video_note_and_model_failure(ctx, conn, cfg, fake_llm):
    video.set_fetcher(Fetcher(long_transcript(95)))
    story, item = rated_video(ctx, 1)
    for _ in range(3):
        fake_llm.script("video", LLMError("yanıt yok"))
    assert await video.pick_daily(ctx) is None
    assert repo_bulletins.entries(conn, ctx.bulletin.id) == {"rest": [story]}      # yalnızca başlıkla listelenir
    assert await video.pick_daily(ctx) == story                         # hat yeniden çalışınca bir kez daha denenir
    call = fake_llm.calls_for("video")[-1]
    assert call.variables["dokum_durumu"] == "zaman damgalı dökümün ilk 60 dakikası"
    body = compose.build_messages(conn, cfg, ctx.bulletin)[1]["body"]
    assert "<i>Uzun video, yalnızca ilk 60 dakikasına baktım.</i>" in body and "· 95 dk ·" in body


async def test_watched_button_toggles_state(ctx, conn, cfg, fake_llm, messenger):
    story, item = rated_video(ctx, 1)
    await video.pick_daily(ctx)
    message = compose.build_messages(conn, cfg, ctx.bulletin)[1]
    repo_bulletins.replace_messages(conn, ctx.bulletin.id, [message])
    sent = await messenger.send(message["body"])
    repo_bulletins.mark_message_sent(conn, repo_bulletins.messages(conn, ctx.bulletin.id)[0]["id"], sent)
    bot = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    await callbacks.handle(bot, f"w:{item['id']}", "cb1", sent)
    assert video.note_of(conn, item["id"])["watched_at"] and messenger.answers[-1] == ("cb1", "İzlendi")
    assert [b.text for b in messenger.sent[-1].keyboard[0]] == ["Aç ↗", "İzlendi ✓", "👍", "👎"]
    await callbacks.handle(bot, f"w:{item['id']}", "cb2", sent)
    assert video.note_of(conn, item["id"])["watched_at"] is None and messenger.answers[-1] == ("cb2", "Geri alındı")
    events = conn.execute("SELECT data FROM events WHERE type='watched' ORDER BY id").fetchall()
    assert [e[0] for e in events] == ['{"on": true}', '{"on": false}']
    await callbacks.handle(bot, "w:99999", "cb3", sent)
    assert messenger.answers[-1] == ("cb3", render.button_expired())
