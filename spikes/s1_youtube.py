"""S1: iki kanalın son videosunun altyazısı ev bağlantısından çekilebiliyor mu?"""
import json

import feedparser
from youtube_transcript_api import YouTubeTranscriptApi

from _common import client, save

CHANNELS = {"AI Engineer": "UCLKPca3kwwd-B59HNr-_lvA", "Murat Karakaya Akademi": "UCrCxCxTFL2ytaDrDYrN4_eA"}

with client() as c:
    for name, cid in CHANNELS.items():
        r = c.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
        feed = feedparser.parse(r.content)
        if name == "AI Engineer":
            save("youtube_aiengineer.xml", r.content)
        tried = 0
        for e in feed.entries[:4]:
            if "/shorts/" in e.link:
                continue
            tried += 1
            vid = e.yt_videoid
            try:
                t = YouTubeTranscriptApi().fetch(vid, languages=("tr", "en"))
                last = t.snippets[-1]
                print(f"{name}: {vid} TAMAM dil={t.language_code} otomatik={t.is_generated} "
                      f"satır={len(t.snippets)} süre={int(last.start + last.duration)}s")
                if name == "AI Engineer":
                    save("youtube_transcript.json", json.dumps(
                        {"video_id": vid, "language_code": t.language_code,
                         "snippets": [{"text": s.text, "start": s.start, "duration": s.duration}
                                      for s in t.snippets[:400]]}, ensure_ascii=False).encode())
                break
            except Exception as exc:  # deneme: hata türünü görmek istiyoruz
                print(f"{name}: {vid} HATA {type(exc).__name__}")
        print(f"{name}: akışta {len(feed.entries)} video, {tried} deneme")
