"""Hugging Face günlük makaleler çekici (docs/03 bölüm 2.6)."""
from __future__ import annotations

from typing import Any

from haberajansi import timeutil
from haberajansi.db.repo_sources import Source
from haberajansi.sources.base import FetchContext, FetchError, FetchResult, RawItem
from haberajansi.sources.registry import register
from haberajansi.sources.rss import SNIPPET_CHARS
from haberajansi.text import htmlutil


def paper_url(paper_id: str) -> str:
    return f"https://huggingface.co/papers/{paper_id}"


def parse_daily_papers(payload: Any, min_upvotes: int) -> list[RawItem]:
    if not isinstance(payload, list):
        raise FetchError("Hugging Face yanıtı liste değil")
    items: list[RawItem] = []
    for entry in payload:
        paper = entry.get("paper") if isinstance(entry, dict) else None
        if not isinstance(paper, dict):
            continue
        paper_id = str(paper.get("id") or "").strip()
        title = htmlutil.clean_title(paper.get("title") or entry.get("title"))
        upvotes = int(paper.get("upvotes") or 0)
        if not paper_id or not title or upvotes < min_upvotes:
            continue
        authors = [a.get("name") for a in paper.get("authors") or [] if isinstance(a, dict) and a.get("name")]
        summary = htmlutil.one_line(paper.get("summary") or entry.get("summary"))
        items.append(RawItem(
            external_id=paper_id,
            kind="paper",
            url=paper_url(paper_id),
            title=title,
            author=", ".join(authors[:3]) + (" ve diğerleri" if len(authors) > 3 else "") if authors else None,
            # Listeye girdiği an: makalenin kendi tarihi günler öncesi olabilir.
            published_at=timeutil.parse_iso(paper.get("submittedOnDailyAt") or entry.get("publishedAt")
                                            or paper.get("publishedAt")),
            snippet=htmlutil.truncate(summary, SNIPPET_CHARS) or None,
            extra={"hf_upvotes": upvotes, "arxiv_id": paper_id},
        ))
    return items


@register("hf_papers")
class HFPapersFetcher:
    async def fetch(self, source: Source, ctx: FetchContext) -> FetchResult:
        response = await ctx.http.get(source.url)
        try:
            payload = response.json()
        except ValueError as exc:
            raise FetchError("Hugging Face yanıtı JSON değil") from exc
        return FetchResult(items=parse_daily_papers(payload, ctx.settings.fetch.hf_papers_min_upvotes))
