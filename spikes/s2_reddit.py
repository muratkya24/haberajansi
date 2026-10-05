"""S2: üç Reddit akışı 65 saniye arayla, [link] ve sıra ayrıştırma, bir yorum akışı."""
import re
import time

import feedparser

from _common import client, save

SUBS = ["LocalLLaMA", "MachineLearning", "AI_Agents"]
LINK = re.compile(r'<a href="([^"]+)">\[link\]</a>')

with client() as c:
    first_post = None
    for i, sub in enumerate(SUBS):
        if i:
            time.sleep(65)
        r = c.get(f"https://www.reddit.com/r/{sub}/top/.rss?t=day")
        print(sub, r.status_code, "kalan:", r.headers.get("x-ratelimit-remaining"),
              "sıfırlanma:", r.headers.get("x-ratelimit-reset"))
        if r.status_code != 200:
            continue
        feed = feedparser.parse(r.content)
        if sub == "LocalLLaMA":
            save("reddit_localllama_top_day.xml", r.content)
        external = 0
        for rank, e in enumerate(feed.entries, 1):
            html = e.content[0].value if e.get("content") else e.get("summary", "")
            m = LINK.search(html)
            link = m.group(1).replace("&amp;", "&") if m else e.link
            if "reddit.com" not in link and "redd.it" not in link:
                external += 1
            if rank == 1:
                print("  1.", e.id, "|", e.title[:60], "|", link[:70])
                first_post = first_post or e.link
        print(f"  madde={len(feed.entries)} dış bağlantılı={external}")
    time.sleep(65)
    r = c.get(first_post.rstrip("/") + "/.rss")
    feed = feedparser.parse(r.content)
    print("yorum akışı", r.status_code, "girdi:", len(feed.entries))
    if r.status_code == 200:
        save("reddit_comments.xml", r.content)
        for e in feed.entries[:3]:
            print("  ", e.id, "|", e.get("author"), "|", len(e.content[0].value if e.get("content") else ""))
