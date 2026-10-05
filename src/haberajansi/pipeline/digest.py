"""Bülten ayıklama: derleme bültenlerinin sayıları ayrı haberlere ayrıştırılır (docs/03 bölüm 6)."""
from __future__ import annotations

import hashlib
import sqlite3

from haberajansi import log, timeutil
from haberajansi.db import repo_bulletins, repo_items, repo_sources
from haberajansi.db.repo_sources import Source
from haberajansi.llm import registry
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.pipeline.run import RunContext
from haberajansi.sources import mentions
from haberajansi.sources.base import RawItem
from haberajansi.sources.http import HttpError
from haberajansi.sources.orchestrate import followed_site_keys
from haberajansi.sources.rss import MAX_LINKS
from haberajansi.text import extract, urls

logger = log.get("digest")

# extra.digested değerleri: sayı bir kez işlenir, sonraki çalıştırmada yeniden istenmez.
DONE, DONE_FAKE, FAILED = "ok", "fake", "failed"


def _usable_links(links: list[tuple[str, str]], issue_url: str, source: Source) -> list[tuple[str, str]]:
    """Haber adayı olabilecek bağlantılar: görsel ve bültenin kendi sayfaları dışındakiler."""
    out, seen = [], set()
    for url, text in links:
        canonical = urls.canonical_url(url)
        if canonical in seen or mentions.is_media_link(url):
            continue
        if urls.same_site(url, issue_url) or urls.same_site(url, source.url):
            continue
        seen.add(canonical)
        out.append((url, text))
    return out


async def _issue_text(ctx: RunContext, issue: sqlite3.Row, extra: dict) -> tuple[str, list[tuple[str, str]]]:
    """Sayının metni ve bağlantıları. Akışta tam metin varsa o, yoksa sayının sayfası çekilir."""
    max_chars = ctx.cfg.settings.fetch.digest_max_chars
    feed_links = [(url, text) for url, text in extra.get("links") or []]
    if issue["content_text"] and feed_links:
        return issue["content_text"][:max_chars], feed_links
    try:
        page = await ctx.http.get(issue["url"])
    except HttpError as exc:
        logger.info("bülten sayısı çekilemedi: %s (%s)", issue["url"], exc.reason)
        return "", feed_links
    text, links = await extract.extract_with_links_async(page.text, issue["url"], max_chars=max_chars)
    return text, links or feed_links


async def process_issue(ctx: RunContext, issue: sqlite3.Row, source: Source, followed: frozenset[str]) -> int:
    """Tek sayıyı işler, yazılan yeni haber sayısını döndürür. Hata durumunda sayı tek madde olarak kalır."""
    conn, cfg = ctx.conn, ctx.cfg
    extra = repo_items.extra_of(issue)
    text, links = await _issue_text(ctx, issue, extra)
    if links and not extra.get("links"):
        # Sayfadan gelen bağlantılar keşif için de kaydedilir.
        extra["links"] = [[url, label[:80]] for url, label in links[:MAX_LINKS]]
        repo_items.set_extra(conn, issue["id"], extra)
        mentions.record_for_items(conn, cfg, followed, [issue["id"]])
    usable = _usable_links(links, issue["url"], source)
    result = FAILED
    written = 0
    if text and usable:
        try:
            out = await run_task(conn, "digest_extract", {
                "en_cok": cfg.settings.fetch.digest_max_items,
                "bulten_adi": source.name,
                "sayi_basligi": issue["title"],
                "baglantilar": "\n".join(f"- {label or '(metinsiz)'} | {url}" for url, label in usable),
                "metin": text,
            }, bulletin_id=ctx.bulletin.id, cfg=cfg)
        except LLMError as exc:
            logger.warning("bülten ayıklanamadı: %s (%s)", source.key, exc)
        else:
            fake = registry.fake_mode()
            # Bağlantılar modelden alınmaz: dönen adres sayının gerçek bağlantı listesinde olmalı.
            allowed = {urls.canonical_url(url): url for url, _ in usable}
            raws, seen = [], set()
            for item in out.items[:cfg.settings.fetch.digest_max_items]:
                canonical = urls.canonical_url(item.url)
                if canonical not in allowed or canonical in seen:
                    continue
                seen.add(canonical)
                digest_id = hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:16]
                raws.append(RawItem(
                    external_id=f"{issue['external_id']}#{digest_id}", kind="article", url=allowed[canonical],
                    title=item.title, snippet=item.summary or None,
                    published_at=timeutil.parse_iso(issue["published_at"]),
                    extra={"via_digest": True, **({"fake": True} if fake else {})}))
            report = repo_items.insert_items(conn, source, raws,
                                             partial_chars=cfg.settings.bulletin.partial_content_chars,
                                             is_backfill=lambda raw: False, via_item_id=issue["id"])
            written = len(report.new_ids)
            result = DONE_FAKE if fake else DONE
    extra["digested"] = result
    repo_items.set_extra(conn, issue["id"], extra)
    return written


async def step_digest(ctx: RunContext) -> None:
    conn, cfg = ctx.conn, ctx.cfg
    sources = {s.id: s for s in repo_sources.list_sources(conn)}
    followed = followed_site_keys(sources.values(), cfg.settings.discovery.generic_sites)
    issues = extracted = 0
    for issue in repo_items.window_items(conn, ctx.bulletin.window_start, kind="digest"):
        source = sources[issue["source_id"]]
        if not source.options.get("digest") or repo_items.extra_of(issue).get("digested"):
            continue
        issues += 1
        try:
            extracted += await process_issue(ctx, issue, source, followed)
        except Exception:  # tek sayının hatası hattı durdurmaz
            logger.exception("bülten sayısı işlenemedi: %s", issue["url"])
    ctx.stat(digest_issues=issues, digest_items=extracted)
    # Madde ekleyen son aşama budur: sonraki bültenin penceresi buradan başlar.
    repo_bulletins.set_window_end(conn, ctx.bulletin, timeutil.iso())
