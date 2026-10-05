from haberajansi.sources.youtube import feed_url, parse_channel_feed
from tests.conftest import fixture_bytes

SHORTS_FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/"
      xmlns="http://www.w3.org/2005/Atom">
 <title>Kanal</title>
 <entry><id>yt:video:AAAAAAAAAAA</id><yt:videoId>AAAAAAAAAAA</yt:videoId><yt:channelId>UC1</yt:channelId>
  <title>Kisa video</title><link rel="alternate" href="https://www.youtube.com/shorts/AAAAAAAAAAA"/>
  <published>2026-10-05T10:00:00+00:00</published></entry>
 <entry><id>yt:video:BBBBBBBBBBB</id><yt:videoId>BBBBBBBBBBB</yt:videoId><yt:channelId>UC1</yt:channelId>
  <title>Uzun &amp; iyi video</title><link rel="alternate" href="https://www.youtube.com/watch?v=BBBBBBBBBBB"/>
  <author><name>Kanal</name></author><published>2026-10-05T09:00:00+00:00</published>
  <media:group><media:description>Bu videoda RAG anlatiliyor.</media:description></media:group></entry>
</feed>"""


def test_channel_feed_fields():
    items = parse_channel_feed(fixture_bytes("youtube_aiengineer.xml"))
    assert len(items) == 15
    first = items[0]
    assert first.kind == "video" and first.external_id == "_fHTqOs5wQA"
    assert first.extra["video_id"] == "_fHTqOs5wQA" and first.extra["channel_id"]
    assert first.url == "https://www.youtube.com/watch?v=_fHTqOs5wQA"
    assert first.author == "AI Engineer" and first.published_at.year == 2026
    assert first.snippet and all(len(i.snippet) <= 600 for i in items)


def test_shorts_are_skipped():
    items = parse_channel_feed(SHORTS_FEED)
    assert [i.external_id for i in items] == ["BBBBBBBBBBB"]
    assert items[0].title == "Uzun & iyi video" and items[0].snippet == "Bu videoda RAG anlatiliyor."


def test_feed_url():
    assert feed_url("UC1") == "https://www.youtube.com/feeds/videos.xml?channel_id=UC1"
