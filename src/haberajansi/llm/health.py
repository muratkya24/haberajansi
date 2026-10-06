"""Model sağlığı: yedeğe düşme, kota dolması ve yanıtsız kalan görevler (docs/04 bölüm 5.1).

Tek veri kaynağı llm_calls tablosudur, ayrı sayaç tutulmaz. Sahte sağlayıcının satırları sayılmaz.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from haberajansi import timeutil
from haberajansi.config import Config
from haberajansi.db import repo_llm
from haberajansi.llm import usage

AUTH_PREFIX = "AuthError:"


@dataclass(frozen=True)
class Unanswered:
    """Bütün roller denendiği halde yanıtsız kalan görev."""
    task: str
    role: str
    provider: str
    reason: str
    auth: bool                    # anahtar yok ya da kabul edilmedi


@dataclass
class BulletinHealth:
    fallbacks: dict[str, int] = field(default_factory=dict)       # yedek model → o modelle yapılan iş sayısı
    quota_models: list[str] = field(default_factory=list)
    unanswered: list[Unanswered] = field(default_factory=list)
    budget: bool = False                                          # uygulamanın kendi günlük ya da aylık sınırı doldu


@dataclass(frozen=True)
class QuotaHit:
    model: str
    role: str
    at: datetime                  # kotanın dolduğu an
    calls: int                    # o modelin bugünkü çağrı sayısı
    fallback_model: str | None    # işlerin sürdüğü yedek model; yoksa None
    backup_only: bool = False     # model hiçbir görevin asıl rolü değil, yalnızca yedek


@dataclass
class RoleWeek:
    role: str
    model: str
    calls: int = 0
    fallbacks: int = 0
    transient: int = 0
    quota_days: int = 0
    unanswered: int = 0


def _unanswered(row: sqlite3.Row) -> Unanswered:
    error = row["error"] or ""
    kind, _, reason = error.partition(": ")
    return Unanswered(row["task"], row["role"], row["provider"], reason or error, error.startswith(AUTH_PREFIX))


def _summarize(rows: list[sqlite3.Row]) -> BulletinHealth:
    health = BulletinHealth()
    for row in rows:
        status = row["status"]
        if status == "ok" and row["primary_role"] and row["primary_role"] != row["role"]:
            health.fallbacks[row["model"]] = health.fallbacks.get(row["model"], 0) + 1
        elif status == "quota_day" and row["model"] not in health.quota_models:
            health.quota_models.append(row["model"])
        elif status == repo_llm.FAILED:
            health.unanswered.append(_unanswered(row))
        elif status == "budget":
            health.budget = True
    return health


def bulletin_health(conn: sqlite3.Connection, bulletin_id: int) -> BulletinHealth:
    """Bir bültenin çağrılarından: yedeğe düşen işler, kotası dolan modeller, yanıtsız görevler."""
    return _summarize(repo_llm.rows_of_bulletin(conn, bulletin_id))


def _day_bounds(day: date | None = None) -> tuple[str, str]:
    start = timeutil.day_start(day)
    return timeutil.iso(start), timeutil.iso(start + timedelta(days=1))


def unanswered_today(conn: sqlite3.Connection) -> list[Unanswered]:
    return [_unanswered(r) for r in repo_llm.rows_between(conn, *_day_bounds()) if r["status"] == repo_llm.FAILED]


def _fallback_model(cfg: Config, role: str, exhausted: set[str]) -> str | None:
    for name in cfg.models.fallback.get(role, []):
        model = cfg.models.roles[name].model
        if model not in exhausted:
            return model
    return None


def quota_today(conn: sqlite3.Connection, cfg: Config) -> list[QuotaHit]:
    """Bugün günlük kotası dolan modeller: sağlayıcı kota hatası verdi ya da rolün rpd sınırına ulaşıldı."""
    rows = repo_llm.rows_between(conn, *_day_bounds())
    calls: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        if row["status"] not in repo_llm.NOT_CALLS:
            calls.setdefault(row["model"], []).append(row)
    hit_at: dict[str, datetime] = {}
    for row in rows:
        if row["status"] == "quota_day":
            hit_at.setdefault(row["model"], timeutil.parse_iso(row["at"]))
    for spec in cfg.models.roles.values():
        own = calls.get(spec.model, [])
        if len(own) >= spec.rpd:
            hit_at.setdefault(spec.model, timeutil.parse_iso(own[spec.rpd - 1]["at"]))
    exhausted = set(hit_at)
    hits = []
    for model, at in hit_at.items():
        role = next((name for name, spec in cfg.models.roles.items() if spec.model == model), "")
        primary_models = {cfg.models.roles[name].model for name in cfg.models.tasks.values()}
        hits.append(QuotaHit(model, role, at, len(calls.get(model, [])), _fallback_model(cfg, role, exhausted),
                             backup_only=model not in primary_models))
    return sorted(hits, key=lambda h: h.at)


def quota_days(conn: sqlite3.Connection, window_days: int) -> dict[date, set[str]]:
    """Son window_days yerel günde sağlayıcının kota hatası verdiği günler ve modeller."""
    today = timeutil.local_date()
    start = timeutil.iso(timeutil.day_start(today - timedelta(days=window_days - 1)))
    days: dict[date, set[str]] = {}
    for row in repo_llm.rows_between(conn, start, _day_bounds()[1]):
        if row["status"] == "quota_day":
            days.setdefault(timeutil.local_date(timeutil.parse_iso(row["at"])), set()).add(row["model"])
    return days


def week_summary(conn: sqlite3.Connection, cfg: Config, days: int = 7) -> list[RoleWeek]:
    """Son günlerin rol başına özeti (/durum ve /maliyet için). Yedeğe düşme, görevin asıl rolüne yazılır."""
    today = timeutil.local_date()
    start = timeutil.iso(timeutil.day_start(today - timedelta(days=days - 1)))
    summary = {name: RoleWeek(name, spec.model) for name, spec in cfg.models.roles.items()}
    quota: dict[str, set[date]] = {}
    for row in repo_llm.rows_between(conn, start, _day_bounds()[1]):
        status = row["status"]
        # Rolün modeli hafta içinde değiştiyse eski modelin çağrıları ayrı satırda gösterilir.
        current = cfg.models.roles.get(row["role"])
        same = current is None or row["model"] in (current.model, "-")       # "-": çağrı olmayan kayıt satırı
        key = row["role"] if same else f"{row['role']}\0{row['model']}"
        entry = summary.setdefault(key, RoleWeek(row["role"], row["model"]))
        if status in repo_llm.NOT_CALLS:
            entry.unanswered += 1
            continue
        entry.calls += 1
        if status == "transient":
            entry.transient += 1
        elif status == "quota_day":
            quota.setdefault(key, set()).add(timeutil.local_date(timeutil.parse_iso(row["at"])))
        elif status == "ok" and row["primary_role"] and row["primary_role"] != row["role"]:
            primary = summary.setdefault(row["primary_role"], RoleWeek(row["primary_role"], "-"))
            primary.fallbacks += 1
    for key, hit_days in quota.items():
        summary[key].quota_days = len(hit_days)
    return list(summary.values())


def upgrade_estimate_tl(conn: sqlite3.Connection, cfg: Config) -> float:
    """Ücretli plana geçilirse tahmini aylık tutar: bu ayın kullanımı liste fiyatıyla, 30 güne oranlanır."""
    elapsed = timeutil.now() - timeutil.month_start()
    days = max(1.0, elapsed.total_seconds() / 86400)
    return usage.month_summary(conn, cfg).list_tl / days * 30
