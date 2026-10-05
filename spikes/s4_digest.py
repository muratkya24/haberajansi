"""S4: The Rundown AI ve TLDR AI son sayı sayfası, bağlantıları koruyarak ayıklanabiliyor mu?"""
import re

import feedparser
import trafilatura

from _common import client, save

FEEDS = {"therundown": "https://www.therundown.ai/feed", "tldr-ai": "https://tldr.tech/api/rss/ai"}
MD_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")

with client() as c:
    for key, url in FEEDS.items():
        entry = feedparser.parse(c.get(url).content).entries[0]
        r = c.get(entry.link)
        save(f"digest_{key}.html", r.content[:400_000])
        md = trafilatura.extract(r.text, url=entry.link, include_links=True, output_format="markdown",
                                 include_comments=False) or ""
        links = MD_LINK.findall(md)
        heads = [ln for ln in md.splitlines() if ln.startswith("#") or ln.startswith("**")]
        print(f"{key}: {entry.title[:60]!r} durum={r.status_code} html={len(r.content)} "
              f"metin={len(md)} bağlantı={len(links)} başlık_satırı={len(heads)}")
        for h in heads[:8]:
            print("   ", h[:90])
