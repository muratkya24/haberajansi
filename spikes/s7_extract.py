"""S7: farklı kaynaklardan sekiz yazı sayfası trafilatura ile ayıklanıyor mu?"""
import time

import feedparser
import trafilatura

from _common import client

FEEDS = ["https://simonwillison.net/atom/everything/", "https://openai.com/news/rss.xml",
         "https://huggingface.co/blog/feed.xml", "https://techcrunch.com/category/artificial-intelligence/feed/",
         "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "https://arstechnica.com/ai/feed/",
         "https://webrazzi.com/kategori/yapay-zeka/feed/", "https://blog.google/technology/ai/rss/"]

with client() as c:
    for feed_url in FEEDS:
        try:
            url = feedparser.parse(c.get(feed_url).content).entries[0].link
            r = c.get(url)
            t0 = time.perf_counter()
            doc = trafilatura.bare_extraction(r.text, url=url, with_metadata=True, include_comments=False)
            ms = int((time.perf_counter() - t0) * 1000)
            text = (doc.text or "") if doc else ""
            print(f"{r.status_code} html={len(r.content):7} metin={len(text):6} {ms:4}ms "
                  f"başlık={(doc.title if doc else None)!r:.60} | {url[:70]}")
        except Exception as exc:
            print("HATA", feed_url, type(exc).__name__, exc)
