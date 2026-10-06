"""Model durumu: OpenRouter listesinin haftalık kopyaları karşılaştırılır (docs/01 Ö13). Model çağrısı yapmaz."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from haberajansi import config as config_mod
from haberajansi import log, timeutil
from haberajansi.bot import render
from haberajansi.config import ModelsStatusSettings
from haberajansi.db import repo_sources
from haberajansi.pipeline.run import RunContext
from haberajansi.sources import artificial_analysis, openrouter
from haberajansi.sources.orchestrate import describe_error
from haberajansi.weekly import run as weekly_run

logger = log.get("weekly")

SECTION = "models"
VARIANT_SEPARATOR = ":"
AA_TOP = 10


@dataclass
class ModelLine:
    id: str                               # ana kimlik (":" öncesi)
    prompt: float | None                  # token başına dolar
    completion: float | None
    context_length: int | None = None
    variants: list[str] = field(default_factory=list)       # ":free", ":batch" gibi ekler
    created: int | None = None


@dataclass
class PriceChange:
    id: str
    prompt: tuple[float, float] | None    # (eski, yeni); değişmediyse None
    completion: tuple[float, float] | None
    ratio: float                          # en büyük oransal değişim


@dataclass
class Status:
    new: list[ModelLine] = field(default_factory=list)
    changes: list[PriceChange] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


# --- kopyalar ---

def save_snapshot(conn: sqlite3.Connection, provider: str, data: list[dict[str, Any]]) -> int:
    cur = conn.execute("INSERT INTO model_snapshots(taken_at, provider, data) VALUES(?, ?, ?)",
                       (timeutil.iso(), provider, json.dumps(data, ensure_ascii=False)))
    return int(cur.lastrowid)


def last_snapshots(conn: sqlite3.Connection, provider: str, count: int = 2) -> list[sqlite3.Row]:
    """Son kopyalar, en yenisi başta."""
    return conn.execute("SELECT * FROM model_snapshots WHERE provider=? ORDER BY taken_at DESC, id DESC LIMIT ?",
                        (provider, count)).fetchall()


def _data(row: sqlite3.Row | None) -> list[dict[str, Any]] | None:
    return json.loads(row["data"]) if row is not None else None


# --- karşılaştırma ---

def base_id(model_id: str) -> str:
    return model_id.split(VARIANT_SEPARATOR)[0]


def grouped(models: list[dict[str, Any]], providers: list[str]) -> dict[str, ModelLine]:
    """Büyük sağlayıcıların modelleri, çeşitler ana kimlik altında toplanmış."""
    lines: dict[str, ModelLine] = {}
    wanted = set(providers)
    for model in models:
        base = base_id(model["id"])
        if base.split("/")[0] not in wanted:
            continue
        variant = model["id"][len(base):]
        line = lines.get(base)
        if line is None or not variant:
            # Fiyat ve bağlam ana modelden alınır; ana model listede yoksa ilk çeşitten.
            line = ModelLine(base, model.get("prompt"), model.get("completion"), model.get("context_length"),
                             line.variants if line else [], model.get("created"))
            lines[base] = line
        if variant:
            line.variants.append(variant)
    return lines


def _change(old: float | None, new: float | None, threshold: float) -> tuple[tuple[float, float] | None, float]:
    if old is None or new is None or old == new:
        return None, 0.0
    ratio = abs(new - old) / old if old > 0 else float("inf")
    return ((old, new), ratio) if ratio >= threshold else (None, 0.0)


def compare(previous: list[dict[str, Any]] | None, current: list[dict[str, Any]], settings: ModelsStatusSettings,
            now: datetime | None = None) -> Status:
    """Yeni modeller (son new_within_days günde eklenen), fiyatı eşik kadar değişenler ve kaldırılanlar."""
    now = now or timeutil.now()
    after = grouped(current, settings.providers)
    cutoff = (now - timedelta(days=settings.new_within_days)).timestamp()
    fresh = [line for line in after.values() if isinstance(line.created, (int, float)) and line.created >= cutoff]
    status = Status(new=sorted(fresh, key=lambda l: (-(l.created or 0), l.id))[:settings.max_new])
    if previous is None:
        return status
    before = grouped(previous, settings.providers)
    for model_id, line in after.items():
        old = before.get(model_id)
        if old is None:
            continue
        prompt, ratio_in = _change(old.prompt, line.prompt, settings.price_change_ratio)
        completion, ratio_out = _change(old.completion, line.completion, settings.price_change_ratio)
        if prompt or completion:
            status.changes.append(PriceChange(model_id, prompt, completion, max(ratio_in, ratio_out)))
    status.changes = sorted(status.changes, key=lambda c: (-c.ratio, c.id))[:settings.max_price_changes]
    status.removed = sorted(set(before) - set(after))
    return status


def intelligence_rows(previous: list[dict[str, Any]] | None, current: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Zekâ endeksine göre ilk 10: {rank, name, creator, index, previous_rank}. previous_rank yoksa None."""
    def ranks(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(models, key=lambda m: (-m["index"], m["name"]))

    before = {m["name"]: n for n, m in enumerate(ranks(previous), start=1)} if previous else {}
    return [{"rank": n, "name": m["name"], "creator": m.get("creator") or "", "index": m["index"],
             "previous_rank": before.get(m["name"]) if previous else n}
            for n, m in enumerate(ranks(current)[:AA_TOP], start=1)]


def status_text(conn: sqlite3.Connection, settings: ModelsStatusSettings) -> str | None:
    """Son kopyalardan "Model durumu" mesajı. Hiç kopya yoksa None."""
    snapshots = last_snapshots(conn, openrouter.PROVIDER)
    if not snapshots:
        return None
    status = compare(_data(snapshots[1]) if len(snapshots) > 1 else None, _data(snapshots[0]), settings,
                     timeutil.parse_iso(snapshots[0]["taken_at"]))
    aa = last_snapshots(conn, artificial_analysis.PROVIDER)
    # Anahtar kaldırıldıysa eski kopya gösterilmez: bölüm yalnızca anahtar varken çıkar.
    top = intelligence_rows(_data(aa[1]) if len(aa) > 1 else None, _data(aa[0])) if aa and aa_key(conn) else []
    return render.models_message(status.new, status.changes, status.removed, top,
                                 timeutil.to_local(timeutil.parse_iso(snapshots[0]["taken_at"])))


# --- hat adımları ---

def _source(conn: sqlite3.Connection, kind: str) -> repo_sources.Source | None:
    return next((s for s in repo_sources.list_sources(conn, schedule="weekly")
                 if s.kind == kind and s.status in ("active", "trial")), None)


def aa_key(conn: sqlite3.Connection) -> str | None:
    source = _source(conn, "artificial_analysis")
    if source is None:
        return None
    return config_mod.secret(str(source.options.get("api_key_env") or "ARTIFICIAL_ANALYSIS_API_KEY"))


async def _take(ctx: RunContext, source: repo_sources.Source, provider: str, loader: Any) -> None:
    try:
        data = await loader()
    except Exception as exc:
        repo_sources.record_failure(ctx.conn, source.id, describe_error(exc), count_day=True)
        raise
    save_snapshot(ctx.conn, provider, data)
    repo_sources.record_success(ctx.conn, source.id, etag=None, last_modified=None, last_item_at=timeutil.iso())


async def fetch(ctx: RunContext) -> None:
    """Haftalık kopyaları alır. Aynı rapor için ikinci kez almaz."""
    conn = ctx.conn
    if ctx.bulletin.stats.get("models_fetched"):
        return
    source = _source(conn, "openrouter")
    if source is not None:
        await _take(ctx, source, openrouter.PROVIDER, lambda: openrouter.fetch(ctx.http, source.url))
    ctx.stat(models_fetched=True)
    aa_source, key = _source(conn, "artificial_analysis"), aa_key(conn)
    if aa_source is not None and key:
        try:
            await _take(ctx, aa_source, artificial_analysis.PROVIDER,
                        lambda: artificial_analysis.fetch(ctx.http, aa_source.url, key))
        except Exception as exc:
            # Ek bölüm isteğe bağlıdır; hatası model durumunu düşürmez. Hata metninde anahtar yoktur.
            logger.warning("Artificial Analysis çekilemedi: %s", describe_error(exc))


def build(ctx: RunContext) -> list[dict[str, Any]]:
    text = status_text(ctx.conn, ctx.cfg.settings.models_status)
    return [weekly_run.message(SECTION, text)] if text else []


weekly_run.register(weekly_run.Section(SECTION, "Model durumu", fetch=fetch, compose=build))
