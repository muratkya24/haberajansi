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
    yield make_ctx(conn, cfg, clock)
    video.set_fetcher(None)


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
