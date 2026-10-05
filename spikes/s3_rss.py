"""S3: kind=rss olan 30 adres ve DeepMind akışı feedparser ile ayrıştırılıyor mu?"""
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import feedparser

from _common import client

doc = (Path(__file__).resolve().parent.parent / "docs" / "03-kaynaklar.md").read_text(encoding="utf-8")
yaml_part = doc.split("```yaml")[1].split("```")[0]
feeds = re.findall(r"\{key: ([\w-]+), name: [^,]+, kind: rss,.*?url: \"([^\"]+)\"", yaml_part, re.S)
feeds.append(("deepmind", "https://deepmind.google/blog/rss.xml"))


def check(pair):
    key, url = pair
    try:
        with client() as c:
            r = c.get(url)
        d = feedparser.parse(r.content)
        dated = sum(1 for e in d.entries if e.get("published_parsed") or e.get("updated_parsed"))
        full = sum(1 for e in d.entries if e.get("content"))
        return f"{key:22} {r.status_code} girdi={len(d.entries):3} tarihli={dated:3} tam_metin={full:3} bozo={d.bozo} {d.version}"
    except Exception as exc:
        return f"{key:22} HATA {type(exc).__name__}: {exc}"


with ThreadPoolExecutor(8) as pool:
    rows = list(pool.map(check, feeds))
print(f"{len(feeds)} akış")
print("\n".join(rows))
