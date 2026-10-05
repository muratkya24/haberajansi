"""S5: Anthropic site haritasından son 7 günün /news/ ve /engineering/ adresleri."""
import re
from datetime import datetime, timedelta, timezone

import trafilatura

from _common import client, save

with client() as c:
    r = c.get("https://www.anthropic.com/sitemap.xml")
    save("anthropic_sitemap.xml", r.content)
    pairs = re.findall(r"<url>\s*<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]+)</lastmod>)?", r.text)
    hits = [(u, lm) for u, lm in pairs if "/news/" in u or "/engineering/" in u]
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    recent = [(u, lm) for u, lm in hits if lm and datetime.fromisoformat(lm.replace("Z", "+00:00")) >= cutoff]
    print(f"durum={r.status_code} toplam={len(pairs)} desen={len(hits)} son7gün={len(recent)}")
    print("lastmod örneği:", hits[0][1] if hits else None)
    for u, lm in recent[:5]:
        print("  ", lm, u)
    target = (recent or hits)[0][0]
    page = c.get(target)
    doc = trafilatura.bare_extraction(page.text, url=target, with_metadata=True, include_comments=False)
    title_tag = re.search(r"<title[^>]*>([^<]+)</title>", page.text)
    print("sayfa:", target, page.status_code)
    print("  <title>:", title_tag.group(1) if title_tag else None)
    print("  trafilatura başlık:", doc.title if doc else None, "| metin:", len(doc.text or "") if doc else 0)
