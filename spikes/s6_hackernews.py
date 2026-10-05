"""S6: Hacker News araması ve bir hikâyenin yorum ağacı. HF makaleler ve OpenRouter örnekleri de kaydedilir."""
import json
import time

from _common import client, save

with client() as c:
    ts = int(time.time()) - 48 * 3600
    r = c.get("https://hn.algolia.com/api/v1/search_by_date",
              params={"tags": "story", "numericFilters": f"created_at_i>{ts},points>=30", "hitsPerPage": 200})
    data = r.json()
    save("hn_search.json", r.content)
    hits = data["hits"]
    print(f"arama durum={r.status_code} hikâye={len(hits)} nbHits={data.get('nbHits')}")
    print("alanlar:", sorted(hits[0].keys()))
    top = max(hits, key=lambda h: h.get("num_comments") or 0)
    print("örnek:", {k: top.get(k) for k in ("objectID", "title", "url", "points", "num_comments", "created_at")})
    r = c.get(f"https://hn.algolia.com/api/v1/items/{top['objectID']}")
    item = r.json()
    kids = item.get("children", [])

    def count(n):
        return 1 + sum(count(k) for k in n.get("children", []))

    print(f"ağaç durum={r.status_code} boyut={len(r.content)} üst_düzey={len(kids)} "
          f"toplam={sum(count(k) for k in kids)}")
    print("yorum alanları:", sorted(kids[0].keys()) if kids else None)
    # kayıt: ilk 40 üst düzey yorum, alt yorumlar ikişerle sınırlı
    for k in kids:
        k["children"] = [dict(ch, children=[]) for ch in k.get("children", [])[:2]]
    item["children"] = kids[:40]
    save("hn_item.json", json.dumps(item, ensure_ascii=False).encode())

    r = c.get("https://huggingface.co/api/daily_papers")
    papers = r.json()
    save("hf_daily_papers.json", json.dumps(papers[:25], ensure_ascii=False).encode())
    p = papers[0]
    print(f"hf durum={r.status_code} kayıt={len(papers)} üst alanlar={sorted(p.keys())}")
    print("  paper alanları:", sorted(p["paper"].keys()))
    print("  örnek:", p["paper"].get("id"), p["paper"].get("upvotes"), p.get("publishedAt"), (p.get("title") or "")[:50])

    r = c.get("https://openrouter.ai/api/v1/models")
    models = r.json()["data"]
    save("openrouter_models.json", json.dumps({"data": models[:120]}, ensure_ascii=False).encode())
    m = models[0]
    print(f"openrouter durum={r.status_code} model={len(models)} alanlar={sorted(m.keys())}")
    print("  örnek:", m["id"], m.get("created"), m.get("context_length"), m.get("pricing"))
