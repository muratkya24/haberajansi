"""Kaynak raporu: aday hesaplama, öneri akışı ve kaynak yaşam döngüsü (docs/01 Ö10, docs/05 bölüm 4.5).

Topluluk ve bülten kaynaklarının andığı siteler `link_mentions` tablosunda birikir. Burada son haftaların
anmalarından aday siteler çıkarılır, akışları bulunur ve haftalık raporda önerilir. Deneme süresi dolan,
susan ve bozulan kaynaklar da aynı bölümde sorulur. Hiçbir kaynak kullanıcı onayı olmadan eklenmez.
"""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from haberajansi import log, timeutil
from haberajansi.bot import keyboards, render
from haberajansi.config import Config, SourceSpec
from haberajansi.db import repo_discovery, repo_misc, repo_sources
from haberajansi.db.repo_sources import Source
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_task
from haberajansi.personalization.tags import slug
from haberajansi.pipeline.run import RunContext
from haberajansi.sources import autodiscover, mentions
from haberajansi.sources.autodiscover import NoFeed, Resolved
from haberajansi.sources.http import HttpError
from haberajansi.sources.orchestrate import followed_site_keys
from haberajansi.text import urls
from haberajansi.weekly import run as weekly_run

logger = log.get("weekly")

SECTION = "discovery"
# Mesajların kuyruktaki bölüm adları; ref_id aday ya da kaynak kimliğidir.
MSG_CANDIDATE, MSG_TRIAL, MSG_QUIET = "candidate", "trial", "quiet"
MAX_WEEKS = 4
TOP_CONTRIBUTORS = 3
NOTE_TITLES = 5
EVENT_ASK, EVENT_SOURCE, EVENT_CANDIDATE = "source_ask", "source_decision", "candidate_decision"


@dataclass(frozen=True)
class Found:
    """Koşulu sağlayan site ve kanıtı."""
    site_key: str
    site_kind: str                # web|youtube
    score: float                  # sinyal ağırlıklarının toplamı
    evidence: dict[str, Any]      # days, weeks, mentions, hn{count, points}, reddit[[ad, sayı]], newsletter, example


@dataclass(frozen=True)
class Result:
    collecting: bool              # veri birikiyor: ilk anmadan bu yana yeterli gün geçmedi
    data_days: int                # ilk anmadan bu yana geçen gün
    candidates: list[Found] = field(default_factory=list)


def followed_keys(conn: sqlite3.Connection, cfg: Config) -> set[str]:
    """Kayıtlı bütün kaynakların site ve kanal anahtarları. Duraklatılan ve çıkarılan kaynak da yeniden önerilmez."""
    sources = repo_sources.list_sources(conn)
    keys = set(followed_site_keys(sources, cfg.settings.discovery.generic_sites))
    for source in sources:
        if source.kind == "youtube":
            channel = source.options.get("channel_id") or source.url.partition("channel_id=")[2]
            if channel:
                keys.add(mentions.youtube_key(channel))
    return keys


def data_days(conn: sqlite3.Connection) -> int:
    """İlk anmadan bu yana geçen gün sayısı; hiç anma yoksa 0."""
    first = timeutil.parse_iso(repo_discovery.first_mention_at(conn))
    return (timeutil.local_date() - timeutil.local_date(first)).days if first else 0


def _evidence(rows: list[sqlite3.Row]) -> dict[str, Any]:
    days = {timeutil.local_date(timeutil.parse_iso(r["seen_at"])) for r in rows}
    span = (timeutil.local_date() - min(days)).days + 1
    hn = [r for r in rows if r["signal"] == "hn"]
    reddit: dict[str, int] = {}
    for row in rows:
        if row["signal"] == "reddit":
            reddit[row["via_name"]] = reddit.get(row["via_name"], 0) + 1
    points = sum(int(json.loads(r["item_extra"] or "{}").get("hn_points") or 0) for r in hn)
    # Örnek: en güçlü anmalardan en yenisi, başlığı olan.
    titled = [r for r in rows if r["title"]] or rows
    best = max(titled, key=lambda r: (r["strength"], r["seen_at"], r["id"]))
    return {
        "days": len(days), "weeks": min(MAX_WEEKS, max(1, math.ceil(span / 7))), "mentions": len(rows),
        "hn": {"count": len(hn), "points": points},
        "reddit": sorted(([name, count] for name, count in reddit.items()), key=lambda pair: (-pair[1], pair[0])),
        "newsletter": sum(1 for r in rows if r["signal"] == "newsletter"),
        "example": {"title": best["title"], "url": best["url"]},
    }


def compute(conn: sqlite3.Connection, cfg: Config) -> Result:
    """Son `window_days` günün anmalarından en çok `max_suggestions` aday (docs/01 Ö10, aday olma koşulu)."""
    settings = cfg.settings.discovery
    age = data_days(conn)
    if repo_discovery.first_mention_at(conn) is None or age < settings.min_data_days:
        return Result(collecting=True, data_days=age)
    since = timeutil.iso(timeutil.now() - timedelta(days=settings.window_days))
    by_site: dict[str, list[sqlite3.Row]] = {}
    for row in repo_discovery.mentions_since(conn, since):
        by_site.setdefault(row["site_key"], []).append(row)
    followed = followed_keys(conn, cfg)
    skip = followed | repo_discovery.blocked_keys(conn) | {mentions.YOUTUBE_PENDING_KEY, mentions.YOUTUBE_UNKNOWN_KEY}
    followed_hosts = {key for key in followed if "/" not in key and ":" not in key}
    found = []
    for site_key, rows in by_site.items():
        # Takip edilen sitenin alt alan adı da (app.ornek.com) aynı yayıncıdır.
        if site_key in skip or any(site_key.endswith("." + host) for host in followed_hosts):
            continue
        kind = rows[0]["site_kind"]
        if kind == "web" and mentions.is_generic(f"https://{site_key}", settings.generic_sites):
            continue
        evidence = _evidence(rows)
        if evidence["days"] < settings.min_distinct_days:
            continue
        found.append(Found(site_key, kind, round(sum(r["strength"] for r in rows), 2), evidence))
    found.sort(key=lambda f: (-f.score, -f.evidence["days"], f.site_key))
    return Result(collecting=False, data_days=age, candidates=found[:settings.max_suggestions])


# --- kaynak ekleme ---

def _unique_key(conn: sqlite3.Connection, base: str) -> str:
    key, n = base or "kaynak", 1
    while repo_sources.get_by_key(conn, key) is not None:
        n += 1
        key = f"{base}-{n}"
    return key


def _source_key(resolved: Resolved) -> str:
    if resolved.kind == "youtube":
        return "yt-" + slug(resolved.name)
    if resolved.kind == "reddit":
        return "reddit-" + slug(str(resolved.options.get("subreddit", resolved.name)))
    if resolved.options.get("release"):
        return slug(str(resolved.options.get("repo", resolved.name)).split("/")[-1]) + "-releases"
    return slug(resolved.site_key)


def existing_source(conn: sqlite3.Connection, resolved: Resolved) -> Source | None:
    """Aynı akışı ya da aynı siteyi izleyen kayıtlı kaynak."""
    sources = repo_sources.list_sources(conn)
    wanted = resolved.url.rstrip("/").lower()
    for source in sources:
        if source.url.rstrip("/").lower() == wanted:
            return source
    for source in sources:
        if resolved.kind == "youtube" and source.kind == "youtube":
            channel = source.options.get("channel_id") or source.url.partition("channel_id=")[2]
            if channel and mentions.youtube_key(channel) == resolved.site_key:
                return source
        elif (resolved.kind == "rss" and not resolved.options.get("release") and source.kind in ("rss", "sitemap")
              and not source.options.get("release")):
            if urls.site_key(source.url) == resolved.site_key:
                return source
    return None


def trial_until(cfg: Config) -> str:
    return timeutil.iso(timeutil.now() + timedelta(days=cfg.settings.discovery.trial_days))


def add_source(conn: sqlite3.Connection, cfg: Config, resolved: Resolved, *, added_by: str) -> Source:
    """Çözülen kaynağı deneme durumunda ekler (docs/01 Ö10, deneme süresi)."""
    spec = SourceSpec(key=_unique_key(conn, _source_key(resolved)), name=resolved.name[:80], kind=resolved.kind,
                      category=resolved.category, url=resolved.url, options=dict(resolved.options))
    source_id = repo_sources.insert(conn, spec, added_by=added_by, status="trial", trial_until=trial_until(cfg))
    return repo_sources.get(conn, source_id)  # type: ignore[return-value]


def _resolved_dict(resolved: Resolved) -> dict[str, Any]:
    return {"kind": resolved.kind, "category": resolved.category, "url": resolved.url, "name": resolved.name,
            "site_key": resolved.site_key, "home_url": resolved.home_url, "options": resolved.options}


# --- aday kararları (düğmeler) ---

class Stale(LookupError):
    """Karar daha önce verilmiş; düğme artık geçerli değil."""


def candidate_view(row: sqlite3.Row) -> dict[str, Any]:
    """Aday mesajının şablona verilen alanları."""
    evidence = repo_discovery.evidence_of(row)
    label = row["site_key"] if row["site_kind"] == "web" else f"YouTube: {row['name'] or row['site_key']}"
    return {"label": label, "home_url": row["home_url"], "note": row["note_tr"], "evidence": evidence,
            "can_add": bool(evidence.get("source"))}


def decide_candidate(conn: sqlite3.Connection, cfg: Config, candidate_id: int, code: str) -> tuple[sqlite3.Row, str]:
    """Ekle (a), Geç (s), Bir daha sorma (n). (aday, sonuç metni) döndürür."""
    row = repo_discovery.candidate(conn, candidate_id)
    if row is None or row["status"] not in ("new", "suggested", "no_feed"):
        raise Stale(f"aday kararı verilmiş: {candidate_id}")
    settings = cfg.settings.discovery
    now = timeutil.iso()
    if code == "a":
        spec = repo_discovery.evidence_of(row).get("source")
        if not spec:
            raise ValueError("akışı bulunamayan aday eklenemez")
        resolved = Resolved(**spec)
        if existing_source(conn, resolved) is None:
            add_source(conn, cfg, resolved, added_by="discovery")
        status, snooze, result = "accepted", None, render.candidate_added(settings.trial_days)
    elif code == "s":
        snooze = timeutil.iso(timeutil.now() + timedelta(days=settings.skip_days))
        status, result = "skipped", render.candidate_skipped(settings.skip_days)
    elif code == "n":
        status, snooze, result = "never", None, render.candidate_never()
    else:
        raise ValueError(code)
    conn.execute("UPDATE candidates SET status=?, decided_at=?, snooze_until=? WHERE id=?",
                 (status, now, snooze, candidate_id))
    repo_misc.add_event(conn, EVENT_CANDIDATE, ref_type="candidate", ref_id=candidate_id,
                        data={"decision": status, "site_key": row["site_key"]})
    return repo_discovery.candidate(conn, candidate_id), result  # type: ignore[return-value]


def decide_source(conn: sqlite3.Connection, cfg: Config, source_id: int, code: str) -> tuple[Source, str]:
    """Kalıcı yap (k), Çıkar (x), Duraklat (p), Kalsın (o). (kaynak, sonuç metni) döndürür."""
    source = repo_sources.get(conn, source_id)
    if source is None:
        raise LookupError(f"kaynak yok: {source_id}")
    if code in ("k", "x"):
        if source.status != "trial":
            raise Stale(f"deneme kararı verilmiş: {source_id}")
        status = "active" if code == "k" else "removed"
        result = render.source_kept() if code == "k" else render.source_removed()
    elif code == "p":
        if source.status not in repo_sources.FETCHED_STATUSES:
            raise Stale(f"kaynak zaten çekilmiyor: {source_id}")
        status, result = "paused", render.source_paused()
    elif code == "o":
        status, result = source.status, render.source_left(cfg.settings.discovery.skip_days)
    else:
        raise ValueError(code)
    if status != source.status:
        repo_sources.set_status(conn, source_id, status)
    if code == "k":
        conn.execute("UPDATE sources SET trial_until=NULL WHERE id=?", (source_id,))
    repo_misc.add_event(conn, EVENT_SOURCE, ref_type="source", ref_id=source_id, data={"decision": code})
    return repo_sources.get(conn, source_id), result  # type: ignore[return-value]


# --- deneme süresi, sessiz ve bozuk kaynaklar ---

@dataclass(frozen=True)
class TrialStats:
    days: int                     # eklendiğinden bu yana geçen gün
    items: int                    # gelen yazı
    must: int                     # üst kademeye giren haberler
    skim: int
    up: int                       # oylar
    down: int


def trial_stats(conn: sqlite3.Connection, source: Source) -> TrialStats:
    added = timeutil.parse_iso(source.added_at) or timeutil.now()
    items = conn.execute("SELECT COUNT(*) FROM items WHERE source_id=? AND is_backfill=0", (source.id,)).fetchone()[0]
    tiers = {r["delivered_tier"]: r["n"] for r in conn.execute(
        "SELECT s.delivered_tier, COUNT(DISTINCT s.id) AS n FROM stories s JOIN items i ON i.story_id = s.id "
        "WHERE i.source_id=? AND s.delivered_tier IN ('must', 'skim') GROUP BY s.delivered_tier", (source.id,))}
    votes = {r["vote"]: r["n"] for r in conn.execute(
        "SELECT st.vote, COUNT(DISTINCT st.story_id) AS n FROM story_state st JOIN items i ON i.story_id = st.story_id "
        "WHERE i.source_id=? AND st.vote != 0 GROUP BY st.vote", (source.id,))}
    return TrialStats(days=max(1, (timeutil.local_date() - timeutil.local_date(added)).days), items=int(items),
                      must=tiers.get("must", 0), skim=tiers.get("skim", 0), up=votes.get(1, 0), down=votes.get(-1, 0))


def _first_ask(conn: sqlite3.Connection, source: Source) -> str | None:
    """Deneme sorusunun ilk sorulduğu an (bu deneme süresi için)."""
    return conn.execute("SELECT MIN(at) FROM events WHERE type=? AND ref_type='source' AND ref_id=? AND at >= ?",
                        (EVENT_ASK, source.id, source.trial_until or "")).fetchone()[0]


def trials_due(conn: sqlite3.Connection) -> list[Source]:
    now = timeutil.iso()
    return [s for s in repo_sources.list_sources(conn, statuses=("trial",)) if s.trial_until and s.trial_until <= now]


def settle_trials(conn: sqlite3.Connection, cfg: Config, *, dry_run: bool) -> tuple[list[int], list[dict[str, Any]]]:
    """Süresi dolan denemeler: (sorulacak kaynaklar, kendiliğinden sonuçlananlar).

    Soru ilk kez sorulduktan `trial_ask_weeks` hafta sonra hâlâ yanıt yoksa kural uygulanır: en az bir
    haberi üst kademeye girdiyse kalıcı olur, girmediyse duraklatılır.
    """
    ask, settled = [], []
    limit = cfg.settings.discovery.trial_ask_weeks * 7
    for source in trials_due(conn):
        first = timeutil.parse_iso(_first_ask(conn, source))
        waited = (timeutil.local_date() - timeutil.local_date(first)).days if first else 0
        if first is None or waited < limit or dry_run:
            ask.append(source.id)
            if not dry_run:
                repo_misc.add_event(conn, EVENT_ASK, ref_type="source", ref_id=source.id, data={"kind": "trial"})
            continue
        stats = trial_stats(conn, source)
        kept = stats.must + stats.skim > 0
        repo_sources.set_status(conn, source.id, "active" if kept else "paused")
        conn.execute("UPDATE sources SET trial_until=NULL WHERE id=?", (source.id,))
        repo_misc.add_event(conn, EVENT_SOURCE, ref_type="source", ref_id=source.id,
                            data={"decision": "auto_keep" if kept else "auto_pause"})
        settled.append({"name": source.name, "kept": kept, "top": stats.must + stats.skim})
    return ask, settled


def _reference(conn: sqlite3.Connection, source: Source) -> str:
    """Kaynağın son içerik verdiği an: son maddenin tarihi, son çekilen madde ya da eklenme anı."""
    fetched = conn.execute("SELECT MAX(fetched_at) FROM items WHERE source_id=? AND is_backfill=0",
                           (source.id,)).fetchone()[0]
    return max(source.last_item_at or "", fetched or "", source.added_at)


def quiet_and_broken(conn: sqlite3.Connection, cfg: Config, skip: set[int]) -> list[dict[str, Any]]:
    """Susmuş ya da bozulmuş kaynaklar. "Kalsın" denen kaynak `skip_days` gün yeniden sorulmaz."""
    settings = cfg.settings.discovery
    since = timeutil.iso(timeutil.now() - timedelta(days=settings.skip_days))
    left = {r["ref_id"] for r in conn.execute(
        "SELECT ref_id FROM events WHERE type=? AND ref_type='source' AND at >= ? AND json_extract(data, '$.decision')='o'",
        (EVENT_SOURCE, since))}
    today = timeutil.local_date()
    found = []
    for source in repo_sources.list_sources(conn, statuses=repo_sources.FETCHED_STATUSES):
        if source.id in skip or source.id in left:
            continue
        if source.fail_streak_days >= settings.broken_days:
            found.append({"id": source.id, "kind": "broken", "days": source.fail_streak_days})
            continue
        if source.schedule != "daily":
            continue
        last = timeutil.parse_iso(_reference(conn, source))
        days = (today - timeutil.local_date(last)).days if last else 0
        if days >= (settings.quiet_days_sparse if source.options.get("sparse") else settings.quiet_days):
            found.append({"id": source.id, "kind": "quiet", "days": days})
    return found


# --- /kaynaklar ve /kaynak_ekle ---

def contribution(conn: sqlite3.Connection, days: int) -> dict[int, int]:
    """Kaynak kimliği → son `days` günde üst kademelere soktuğu haber sayısı (ana kaynağı olduğu haberler)."""
    since = timeutil.iso(timeutil.now() - timedelta(days=days))
    rows = conn.execute(
        "SELECT i.source_id AS source_id, COUNT(*) AS n FROM stories s JOIN items i ON i.id = s.canonical_item_id "
        "WHERE s.delivered_tier IN ('must', 'skim') AND s.delivered_at >= ? GROUP BY i.source_id", (since,))
    return {r["source_id"]: int(r["n"]) for r in rows}


def sources_overview(conn: sqlite3.Connection, cfg: Config) -> dict[str, Any]:
    """İki katmanlı liste (docs/01 Ö10): ana kaynaklar katkıya göre, deneme süresindekiler ve bekleyen adaylar."""
    counts = contribution(conn, cfg.settings.discovery.contribution_days)
    sources = repo_sources.list_sources(conn)
    today = timeutil.local_date()
    main = sorted(((s.name, counts.get(s.id, 0)) for s in sources if s.status == "active"),
                  key=lambda pair: (-pair[1], pair[0].lower()))
    trials = []
    for source in sources:
        if source.status == "trial":
            until = timeutil.parse_iso(source.trial_until)
            left = (timeutil.local_date(until) - today).days if until else 0
            trials.append((source.name, max(0, left), counts.get(source.id, 0)))
    pending = [(candidate_view(row)["label"], row["home_url"], row["status"] == "no_feed")
               for row in repo_discovery.open_candidates(conn)]
    return {"main": main, "trials": trials, "pending": pending,
            "paused": [s.name for s in sources if s.status == "paused"],
            "days": cfg.settings.discovery.contribution_days}


def add_by_address(conn: sqlite3.Connection, cfg: Config, resolved: Resolved) -> tuple[Source, str]:
    """Kullanıcının verdiği kaynağı ekler. (kaynak, sonuç) döndürür: added|exists|resumed|retrial."""
    existing = existing_source(conn, resolved)
    if existing is None:
        return add_source(conn, cfg, resolved, added_by="user"), "added"
    if existing.status in repo_sources.FETCHED_STATUSES:
        return existing, "exists"
    if existing.status == "paused":
        repo_sources.set_status(conn, existing.id, "active")
        outcome = "resumed"
    else:
        repo_sources.set_status(conn, existing.id, "trial")
        conn.execute("UPDATE sources SET trial_until=? WHERE id=?", (trial_until(cfg), existing.id))
        outcome = "retrial"
    conn.execute("UPDATE sources SET fail_streak_days=0, last_error=NULL WHERE id=?", (existing.id,))
    return repo_sources.get(conn, existing.id), outcome  # type: ignore[return-value]


# --- haftalık rapor bölümü ---

def contributors(conn: sqlite3.Connection, bulletin_ids: list[int]) -> list[tuple[str, int]]:
    """Haftanın bültenlerinde üst kademelere en çok haber sokan kaynaklar."""
    if not bulletin_ids:
        return []
    marks = ",".join("?" * len(bulletin_ids))
    rows = conn.execute(
        f"SELECT src.name AS name, COUNT(DISTINCT e.story_id) AS n FROM bulletin_entries e "
        f"JOIN stories s ON s.id = e.story_id JOIN items i ON i.id = s.canonical_item_id "
        f"JOIN sources src ON src.id = i.source_id WHERE e.bulletin_id IN ({marks}) AND e.section IN ('must', 'skim') "
        f"GROUP BY src.id ORDER BY n DESC, src.name LIMIT ?", [*bulletin_ids, TOP_CONTRIBUTORS]).fetchall()
    return [(r["name"], int(r["n"])) for r in rows]


async def _resolve_candidate(ctx: RunContext, found: Found) -> int | None:
    """Adayın akışını bulur ve aday kaydını günceller. Geçici ağ hatasında aday bu hafta önerilmez."""
    conn = ctx.conn
    existing = repo_discovery.candidate_by_key(conn, found.site_key)
    default = (autodiscover.CHANNEL_URL.format(id=found.site_key.partition(":")[2]) if found.site_kind == "youtube"
               else f"https://{found.site_key}")
    home = (existing["home_url"] if existing and existing["home_url"] else None) or default
    evidence = dict(found.evidence)
    fields: dict[str, Any] = {"score": found.score, "home_url": home}
    status = "suggested"
    try:
        resolved = await autodiscover.resolve(ctx.http, home)
    except NoFeed as exc:
        logger.info("aday takip edilemiyor: %s (%s)", found.site_key, exc)
        status = "no_feed"
    except HttpError as exc:
        logger.info("aday şimdilik çözülemedi: %s (%s)", found.site_key, exc.reason)
        return None
    else:
        if existing_source(conn, resolved) is not None:
            return None                                   # akışı zaten izleniyor
        evidence["source"] = _resolved_dict(resolved)
        fields.update(feed_url=resolved.url, home_url=resolved.home_url)
        if found.site_kind == "youtube" or not (existing and existing["name"]):
            fields["name"] = resolved.name
    if not ctx.dry_run:
        # Yanıtsız kalan öneri `skip_days` gün yeniden önerilmez.
        fields.update(status=status, suggested_at=timeutil.iso(),
                      snooze_until=timeutil.iso(timeutil.now() + timedelta(days=ctx.cfg.settings.discovery.skip_days)))
    return repo_discovery.upsert_candidate(conn, found.site_key, found.site_kind, evidence=evidence, **fields)


async def fetch(ctx: RunContext) -> None:
    """Adayları hesaplar, akışlarını bulur; deneme, sessiz ve bozuk kaynakları belirler. Rapor başına bir kez."""
    if SECTION in ctx.bulletin.stats:
        return
    conn, cfg = ctx.conn, ctx.cfg
    try:
        await autodiscover.resolve_pending_youtube(conn, cfg, ctx.http)
    except Exception:
        logger.exception("YouTube anmaları çözülemedi")       # adaylar eldeki anmalarla hesaplanır
    result = compute(conn, cfg)
    candidates = [cid for found in result.candidates if (cid := await _resolve_candidate(ctx, found)) is not None]
    ask, settled = settle_trials(conn, cfg, dry_run=ctx.dry_run)
    ctx.stat(discovery={"collecting": result.collecting, "data_days": result.data_days, "candidates": candidates,
                        "trials": ask, "settled": settled, "quiet": quiet_and_broken(conn, cfg, set(ask))})


def _example_titles(conn: sqlite3.Connection, cfg: Config, site_key: str) -> list[str]:
    since = timeutil.iso(timeutil.now() - timedelta(days=cfg.settings.discovery.window_days))
    rows = conn.execute("SELECT DISTINCT title FROM link_mentions WHERE site_key=? AND seen_at >= ? AND title IS NOT NULL "
                        "ORDER BY seen_at DESC LIMIT ?", (site_key, since, NOTE_TITLES)).fetchall()
    return [r["title"] for r in rows]


async def enrich(ctx: RunContext) -> None:
    """Adayların ne hakkında yazdığını model tek satırla anlatır. Model yoksa öneri açıklamasız gösterilir."""
    state = ctx.bulletin.stats.get(SECTION) or {}
    rows = [repo_discovery.candidate(ctx.conn, cid) for cid in state.get("candidates", [])]
    rows = [r for r in rows if r is not None]
    if not rows or ctx.bulletin.stats.get("discovery_notes"):
        return
    payload = [{"id": r["id"], "site": r["name"] or r["site_key"],
                "titles": _example_titles(ctx.conn, ctx.cfg, r["site_key"])} for r in rows]
    ctx.stat(discovery_notes=True)
    try:
        out = await run_task(ctx.conn, "candidate_note", {"adaylar_json": json.dumps(payload, ensure_ascii=False)},
                             bulletin_id=ctx.bulletin.id, cfg=ctx.cfg)
    except LLMError as exc:
        logger.warning("aday açıklamaları yazılamadı: %s", exc)
        return
    known = {r["id"] for r in rows}
    for item in out.items:
        if item.id in known and item.not_tr:              # kimlik girdideki kümeyle karşılaştırılır
            ctx.conn.execute("UPDATE candidates SET note_tr=? WHERE id=?", (item.not_tr, item.id))


def candidate_message(row: sqlite3.Row) -> dict[str, Any]:
    view = candidate_view(row)
    return weekly_run.message(MSG_CANDIDATE, render.candidate_message(**view),
                              keyboards.candidate_keyboard(row["id"], can_add=view["can_add"]), ref_id=row["id"])


def build(ctx: RunContext) -> list[dict[str, Any]]:
    conn, cfg = ctx.conn, ctx.cfg
    state = ctx.bulletin.stats.get(SECTION)
    if state is None:
        return []                                         # hazırlanamadı; not başlıkta
    sources = repo_sources.list_sources(conn)
    notes = []
    if state["collecting"]:
        notes.append(render.discovery_collecting(state["data_days"], cfg.settings.discovery.min_data_days))
    elif not state["candidates"]:
        notes.append(render.discovery_none())
    messages = [weekly_run.message(SECTION, render.sources_summary(
        active=sum(1 for s in sources if s.status == "active"), trial=sum(1 for s in sources if s.status == "trial"),
        contributors=contributors(conn, [b.id for b in weekly_run.week_bulletins(ctx)]), notes=notes))]
    for candidate_id in state["candidates"]:
        row = repo_discovery.candidate(conn, candidate_id)
        if row is not None:
            messages.append(candidate_message(row))
    by_id = {s.id: s for s in sources}
    for source_id in state["trials"]:
        source = by_id.get(source_id)
        if source is not None and source.status == "trial":
            messages.append(weekly_run.message(MSG_TRIAL, render.trial_ended_message(source.name, **vars(
                trial_stats(conn, source))), keyboards.trial_keyboard(source.id), ref_id=source.id))
    for entry in state["settled"]:
        messages.append(weekly_run.message(MSG_TRIAL, render.trial_settled(
            entry["name"], kept=entry["kept"], top=entry["top"], weeks=cfg.settings.discovery.trial_ask_weeks)))
    for entry in state["quiet"]:
        source = by_id.get(entry["id"])
        if source is None or source.status not in repo_sources.FETCHED_STATUSES:
            continue
        body = (render.broken_message(source.name, entry["days"], source.last_error) if entry["kind"] == "broken"
                else render.quiet_message(source.name, entry["days"]))
        messages.append(weekly_run.message(MSG_QUIET, body, keyboards.quiet_keyboard(source.id), ref_id=source.id))
    return messages


weekly_run.register(weekly_run.Section(SECTION, "Kaynak raporu", fetch=fetch, enrich=enrich, compose=build))
