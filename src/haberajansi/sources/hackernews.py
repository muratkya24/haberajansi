"""Hacker News çekici (docs/03 bölüm 2.3). Algolia arama uç noktası."""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from haberajansi import timeutil
from haberajansi.db.repo_sources import Source
from haberajansi.sources.base import FetchContext, FetchError, FetchResult, RawItem
from haberajansi.sources.registry import register
from haberajansi.text import htmlutil, urls

HITS_PER_PAGE = 200
ITEM_API = "https://hn.algolia.com/api/v1/items/{id}"

# Ön elek: kesin karar değerlendirme aşamasında modelindir (is_tech). Yapay zekâ başlıkları ve takip edilen
# sitelerin yazıları düşük puanla, diğer başlıklar yalnızca yüksek puanla (hn_min_points_general) alınır.
# Kısaltmalar büyük küçük harfe duyarlıdır ("AI" evet, "ai" hayır), diğerleri değildir.
_ACRONYMS = re.compile(r"(?<![\w.])(AI|A\.I\.|LLMs?|GPT|RAG|MCP|AGI|GPUs?)(?![\w])")
_WORDS = re.compile(
    r"\b(Claude|Gemini|OpenAI|Anthropic|DeepSeek|Mistral|Llama|Qwen|agents?|agentic|transformers?|neural|"
    r"machine learning|deep learning|models?|inference|fine-?tun\w*|prompt\w*|Copilot|Cursor|diffusion|"
    r"embeddings?|Hugging ?Face|Ollama|NVIDIA|tokens?|chatbots?|vector|LLMs?|GPT-?\w*)\b",
    re.IGNORECASE,
)


def discussion_url(story_id: str | int) -> str:
    return f"https://news.ycombinator.com/item?id={story_id}"


def passes_prefilter(title: str, url: str | None, followed_sites: frozenset[str] = frozenset(), *,
                     points: int = 0, general_min: int | None = None) -> bool:
    if _ACRONYMS.search(title) or _WORDS.search(title):
        return True
    if bool(url) and urls.site_key(url) in followed_sites:
        return True
    return general_min is not None and points >= general_min


def parse_search(payload: dict[str, Any], followed_sites: frozenset[str] = frozenset(),
                 general_min: int | None = None) -> list[RawItem]:
    items: list[RawItem] = []
    for hit in payload.get("hits", []):
        story_id = str(hit.get("objectID") or "")
        title = htmlutil.clean_title(hit.get("title"))
        if not story_id or not title:
            continue
        link = (hit.get("url") or "").strip()
        if not passes_prefilter(title, link, followed_sites, points=int(hit.get("points") or 0),
                                general_min=general_min):
            continue
        items.append(RawItem(
            external_id=story_id,
            kind="post",
            url=link or discussion_url(story_id),
            title=title,
            author=hit.get("author"),
            published_at=timeutil.parse_iso(hit.get("created_at")),
            discussion_url=discussion_url(story_id),
            extra={"hn_id": int(story_id) if story_id.isdigit() else story_id,
                   "hn_points": int(hit.get("points") or 0),
                   "hn_comments": int(hit.get("num_comments") or 0)},
        ))
    return items


@register("hackernews")
class HackerNewsFetcher:
    async def fetch(self, source: Source, ctx: FetchContext) -> FetchResult:
        fetch = ctx.settings.fetch
        # Yeni hikâye henüz puan toplamamış olabilir; geri bakış ertesi gün yakalar.
        since = int((ctx.window_end - timedelta(hours=fetch.hn_lookback_hours)).timestamp())
        response = await ctx.http.get(source.url, params={
            "tags": "story",
            "numericFilters": f"created_at_i>{since},points>={fetch.hn_min_points}",
            "hitsPerPage": HITS_PER_PAGE,
        })
        try:
            payload = response.json()
        except ValueError as exc:
            raise FetchError("Hacker News yanıtı JSON değil") from exc
        if not isinstance(payload, dict) or "hits" not in payload:
            raise FetchError("Hacker News yanıtında 'hits' alanı yok")
        return FetchResult(items=parse_search(payload, ctx.followed_sites, fetch.hn_min_points_general))
