"""Kayıtları gerçek kaynaklardan yeniden çeker: uv run python tests/fixtures/record.py [ad ...]

Herkese açık içerik. Büyük akışlar ilk girdileriyle sınırlanır (dosya başına en çok ~200 KB).
Reddit kayıtları 65 saniye kuralı yüzünden burada değil, spikes/s2_reddit.py ile alınır.
Hacker News yorum ağacı, altyazı ve bülten sayı sayfaları da spikes/ altındaki betiklerle alınır.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
MAX_BYTES = 200_000

FEEDS = {
    "feed_simonwillison.xml": "https://simonwillison.net/atom/everything/",
    "feed_therundown.xml": "https://www.therundown.ai/feed",
    "feed_openai.xml": "https://openai.com/news/rss.xml",
    "feed_huggingface.xml": "https://huggingface.co/blog/feed.xml",
    "feed_claude_code_releases.xml": "https://github.com/anthropics/claude-code/releases.atom",
    "feed_webrazzi.xml": "https://webrazzi.com/kategori/yapay-zeka/feed/",
    "feed_lobsters.xml": "https://lobste.rs/t/ai.rss",
    "feed_latentspace.xml": "https://www.latent.space/feed",
    "youtube_aiengineer.xml": "https://www.youtube.com/feeds/videos.xml?channel_id=UCLKPca3kwwd-B59HNr-_lvA",
}
OTHERS = {
    "anthropic_sitemap.xml": "https://www.anthropic.com/sitemap.xml",
    "hf_daily_papers.json": "https://huggingface.co/api/daily_papers",
}
# Tam metin okuma (adım 4.6) için yazı sayfaları: uzun, orta ve Türkçe birer örnek.
PAGES = {
    "page_simonwillison.html": "https://simonwillison.net/2026/Oct/3/default-hard-budget-caps/",
    "page_huggingface.html": "https://huggingface.co/blog/open-tts-leaderboard",
    "page_webrazzi.html": "https://webrazzi.com/2026/10/05/google-gemini-da-ucretsiz-ve-ai-plus-kullanicilarinin-model-erisimini-kisitliyor/",
}
# Yükselen depolar (adım 10.5). Sayfa ~600 KB; yalnızca depo satırları saklanır.
TRENDING = {
    "github_trending_weekly.html": "https://github.com/trending?since=weekly",
    "github_trending_python_weekly.html": "https://github.com/trending/python?since=weekly",
}
# Akış bulma (adım 11.2): akış etiketi olan ve olmayan birer ana sayfa, oEmbed yanıtı ve kanal sayfasının başı.
HOMES = {
    "home_with_feed.html": "https://simonwillison.net/",
    "home_without_feed.html": "https://eugeneyan.com/",
}
OEMBED = {"youtube_oembed.json": "https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=_fHTqOs5wQA&format=json"}
# Kanal sayfası ~1,7 MB; yalnızca link ve meta etiketleri saklanır.
CHANNEL = {"youtube_channel_head.html": "https://www.youtube.com/@aiDotEngineer"}
HEAD_TAG = re.compile(rb"<(?:link|meta)\b[^>]*>")
ARTICLE = re.compile(rb'<article class="Box-row">.*?</article>', re.S)
NOISE = re.compile(rb"\s+data-hydro-click(?:-hmac)?=\"[^\"]*\"", re.S)
ENTRY = re.compile(rb"<(item|entry)[\s>].*?</\1>", re.S)


def trim_feed(data: bytes, limit: int = MAX_BYTES) -> bytes:
    """Akışı geçerli XML olarak kalacak biçimde ilk girdileriyle sınırlar."""
    if len(data) <= limit:
        return data
    matches = list(ENTRY.finditer(data))
    if not matches:
        return data[:limit]
    head, tail = data[:matches[0].start()], data[matches[-1].end():]
    kept, size = [], len(head) + len(tail)
    for m in matches:
        if kept and size + len(m.group(0)) > limit:
            break
        kept.append(m.group(0))
        size += len(m.group(0))
    return head + b"\n".join(kept) + tail


def trim_trending(data: bytes) -> bytes:
    """Sayfadan depo satırlarını alır; yalnızca izleme öznitelikleri atılır, satırların yapısı aynı kalır."""
    rows = [NOISE.sub(b"", m.group(0)) for m in ARTICLE.finditer(data)]
    return b"<html><body><main>\n" + b"\n".join(rows) + b"\n</main></body></html>\n"


def trim_head(data: bytes) -> bytes:
    """Sayfadaki link ve meta etiketleri (YouTube kanal kimliğini gövdedeki meta etiketlerinde de verir)."""
    return b"<html><head>\n" + b"\n".join(HEAD_TAG.findall(data)[:200]) + b"\n</head><body></body></html>\n"


def main(names: list[str]) -> None:
    targets = {**FEEDS, **OTHERS, **PAGES, **TRENDING, **HOMES, **OEMBED, **CHANNEL}
    if names:
        targets = {k: v for k, v in targets.items() if k in names}
    with httpx.Client(headers={"User-Agent": UA}, timeout=20, follow_redirects=True) as client:
        for name, url in targets.items():
            response = client.get(url)
            response.raise_for_status()
            data = response.content
            if name in FEEDS:
                data = trim_feed(data)
            elif name in TRENDING:
                data = trim_trending(data)
            elif name in PAGES or name in HOMES:
                data = data[:MAX_BYTES]
            elif name in CHANNEL:
                data = trim_head(data)
            elif name in OEMBED:
                data = json.dumps(response.json(), ensure_ascii=False).encode()
            elif name.endswith(".json"):
                data = json.dumps(response.json()[:25], ensure_ascii=False).encode()
            (HERE / name).write_bytes(data)
            print(f"{name}: {len(response.content)} -> {len(data)} bayt")


if __name__ == "__main__":
    main(sys.argv[1:])
