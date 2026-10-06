"""Model karşılaştırma aracı (docs/01 D6): aynı haberleri farklı rollerin modellerine özetletir.

Çıktı out/ altında Markdown raporudur: haber başına yan yana özetler, rol başına token ve liste fiyatıyla maliyet.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from haberajansi import paths, timeutil
from haberajansi.config import Config
from haberajansi.db import repo_stories
from haberajansi.llm import registry, usage
from haberajansi.llm.base import LLMError
from haberajansi.llm.runner import run_with_role
from haberajansi.pipeline import brief

TASK = "brief"
FIELDS = (("ne_cikti", "Ne çıktı"), ("neden_onemli", "Neden önemli"), ("dikkat", "Dikkat"))


@dataclass
class RoleTotals:
    role: str
    provider: str
    model: str
    calls: int = 0
    failed: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    list_usd: float = 0.0


@dataclass
class Comparison:
    stories: list[dict[str, Any]] = field(default_factory=list)   # title, url, status, outputs{rol: sözlük | hata metni}
    totals: list[RoleTotals] = field(default_factory=list)


def pick_stories(conn: sqlite3.Connection, count: int) -> list[sqlite3.Row]:
    """Son haberlerden metni okunmuş olanlar (özet görevi tam metinle anlamlıdır); yetmezse diğer son haberler."""
    with_text = conn.execute(
        "SELECT s.* FROM stories s JOIN items i ON i.id = s.canonical_item_id WHERE i.content_text IS NOT NULL "
        "AND s.kind IN ('article', 'post', 'paper') ORDER BY s.id DESC LIMIT ?", (count,)).fetchall()
    if len(with_text) >= count:
        return with_text
    seen = {s["id"] for s in with_text}
    rest = conn.execute("SELECT * FROM stories WHERE kind IN ('article', 'post', 'paper') ORDER BY id DESC LIMIT ?",
                        (count * 3,)).fetchall()
    return [*with_text, *[s for s in rest if s["id"] not in seen]][:count]


def _usage_since(conn: sqlite3.Connection, last_id: int) -> tuple[int, int]:
    row = conn.execute("SELECT COALESCE(SUM(input_tokens), 0), COALESCE(SUM(output_tokens), 0) FROM llm_calls "
                       "WHERE id > ?", (last_id,)).fetchone()
    return int(row[0]), int(row[1])


async def compare(conn: sqlite3.Connection, cfg: Config, roles: list[str], count: int) -> Comparison:
    unknown = [name for name in roles if name not in cfg.models.roles]
    if unknown:
        raise ValueError(f"Bilinmeyen rol: {', '.join(unknown)}. Tanımlı roller: {', '.join(cfg.models.roles)}")
    result = Comparison(totals=[RoleTotals(name, cfg.models.roles[name].provider, cfg.models.roles[name].model)
                                for name in roles])
    for story in pick_stories(conn, count):
        variables, _, status, confidence = brief.brief_variables(conn, cfg, story)
        items = repo_stories.items_of(conn, story["id"])
        entry: dict[str, Any] = {"title": story["title"], "url": items[0]["url"] if items else "", "status": confidence,
                                 "outputs": {}}
        for totals in result.totals:
            last_id = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM llm_calls").fetchone()[0])
            try:
                out = await run_with_role(conn, TASK, variables, totals.role, cfg=cfg)
                entry["outputs"][totals.role] = out.model_dump()
            except LLMError as exc:
                entry["outputs"][totals.role] = f"yanıt alınamadı: {exc}"
                totals.failed += 1
            tokens_in, tokens_out = _usage_since(conn, last_id)
            totals.calls += 1
            totals.input_tokens += tokens_in
            totals.output_tokens += tokens_out
            totals.list_usd += usage.cost_usd(cfg.models.roles[totals.role], tokens_in, tokens_out)
        result.stories.append(entry)
    return result


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def to_markdown(cfg: Config, comparison: Comparison) -> str:
    rate = cfg.models.limits.usd_try
    fake = " (sahte model kipi: çıktılar ve token sayıları gerçek değildir)" if registry.fake_mode() else ""
    lines = [f"# Model karşılaştırması · {timeutil.local_now():%d.%m.%Y %H:%M}", "",
             f"Görev: ayrıntılı özet (`{TASK}`). {len(comparison.stories)} haber, {len(comparison.totals)} rol{fake}.", "",
             "## Token ve maliyet", "",
             "| Rol | Model | Çağrı | Başarısız | Girdi token | Çıktı token | Liste fiyatı (USD) | Liste fiyatı (TL) |",
             "|---|---|---|---|---|---|---|---|"]
    for t in comparison.totals:
        lines.append(f"| {t.role} | {_cell(t.provider)} / {_cell(t.model)} | {t.calls} | {t.failed} | {t.input_tokens} | "
                     f"{t.output_tokens} | {t.list_usd:.4f} | {t.list_usd * rate:.2f} |")
    lines += ["", f"Kur: 1 dolar {rate} TL (`config/models.yaml`). Ücretsiz katmanda fiilen ödenen tutar 0'dır.", ""]
    for number, story in enumerate(comparison.stories, start=1):
        lines += [f"## {number}. {story['title']}", "", f"{story['url']} · okuma durumu: {story['status']}", "",
                  "| Alan | " + " | ".join(t.role for t in comparison.totals) + " |",
                  "|---|" + "---|" * len(comparison.totals)]
        for key, label in FIELDS:
            cells = []
            for t in comparison.totals:
                out = story["outputs"].get(t.role)
                cells.append(_cell(out.get(key) or "-") if isinstance(out, dict) else _cell(out))
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


async def run(conn: sqlite3.Connection, cfg: Config, roles: list[str], count: int) -> Path:
    comparison = await compare(conn, cfg, roles, count)
    path = paths.out_dir() / f"model-karsilastirma-{timeutil.local_now():%Y%m%d-%H%M}.md"
    path.write_text(to_markdown(cfg, comparison), encoding="utf-8")
    return path
