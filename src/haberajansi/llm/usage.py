"""Kullanım sayaçları, sınır denetimi, hız sınırlama ve maliyet hesabı."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from haberajansi import timeutil
from haberajansi.config import Config, LimitsSpec, RoleSpec
from haberajansi.db import repo_llm
from haberajansi.llm.base import BudgetExceeded

# Rol başına son çağrının anı (süreç içinde).
_last_call: dict[str, datetime] = {}


def reset() -> None:
    _last_call.clear()


def _today() -> tuple[str, str]:
    start = timeutil.day_start()
    return timeutil.iso(start), timeutil.iso(start + timedelta(days=1))


def _month() -> tuple[str, str]:
    return timeutil.iso(timeutil.month_start()), timeutil.iso(timeutil.now() + timedelta(seconds=1))


def today_usage(conn: sqlite3.Connection) -> repo_llm.UsageRow:
    return repo_llm.usage_between(conn, *_today())


def role_requests_today(conn: sqlite3.Connection, role: str) -> int:
    return repo_llm.usage_between(conn, *_today(), role=role).requests


def quota_hit_today(conn: sqlite3.Connection, spec: RoleSpec) -> bool:
    """Bu model bugün günlük kota hatası verdi mi. Verdiyse günün geri kalanında denenmez."""
    return repo_llm.quota_hit(conn, spec.provider, spec.model, *_today())


def check_daily(conn: sqlite3.Connection, limits: LimitsSpec) -> None:
    """Genel günlük sınırlar. Dolmuşsa BudgetExceeded; çağrı yapılmaz."""
    used = today_usage(conn)
    if used.requests >= limits.daily_requests:
        raise BudgetExceeded(f"günlük istek sınırı doldu ({used.requests}/{limits.daily_requests})")
    if used.input_tokens >= limits.daily_input_tokens:
        raise BudgetExceeded(f"günlük girdi token sınırı doldu ({used.input_tokens}/{limits.daily_input_tokens})")
    if used.output_tokens >= limits.daily_output_tokens:
        raise BudgetExceeded(f"günlük çıktı token sınırı doldu ({used.output_tokens}/{limits.daily_output_tokens})")


def near_daily_limit(conn: sqlite3.Connection, limits: LimitsSpec) -> bool:
    """Günlük sınırlardan birine yaklaşıldı mı (docs/01 D2): isteğe bağlı işler atlanır, özetlere yer kalır."""
    used = today_usage(conn)
    ratio = limits.optional_stop_ratio
    return (used.requests >= ratio * limits.daily_requests or used.input_tokens >= ratio * limits.daily_input_tokens
            or used.output_tokens >= ratio * limits.daily_output_tokens)


def cost_usd(spec: RoleSpec, input_tokens: int, output_tokens: int) -> float:
    """Liste fiyatıyla karşılık: fiyatlar milyon token başına dolar."""
    return (input_tokens * spec.price_in + output_tokens * spec.price_out) / 1_000_000


@dataclass
class RoleCost:
    role: str
    model: str
    requests: int
    input_tokens: int
    output_tokens: int
    list_usd: float
    paid_usd: float


@dataclass
class MonthSummary:
    roles: list[RoleCost] = field(default_factory=list)
    usd_try: float = 0.0

    @property
    def list_usd(self) -> float:
        return sum(r.list_usd for r in self.roles)

    @property
    def paid_usd(self) -> float:
        return sum(r.paid_usd for r in self.roles)

    @property
    def list_tl(self) -> float:
        return self.list_usd * self.usd_try

    @property
    def paid_tl(self) -> float:
        return self.paid_usd * self.usd_try


def month_summary(conn: sqlite3.Connection, cfg: Config) -> MonthSummary:
    """Bu ayın rol başına kullanımı. free_tier rollerde fiilen ödenen 0 sayılır."""
    summary = MonthSummary(usd_try=cfg.models.limits.usd_try)
    for row in repo_llm.usage_by_role(conn, *_month()):
        spec = cfg.models.roles.get(row.role)
        if spec is None or spec.model != row.model:
            # Rolün modeli ay içinde değiştiyse fiyat, o modeli şimdi kullanan rolden alınır; yoksa bilinmez, 0 sayılır.
            spec = next((s for s in cfg.models.roles.values() if s.model == row.model), None)
        priced = spec is not None
        list_usd = cost_usd(spec, row.input_tokens, row.output_tokens) if priced else 0.0
        paid = 0.0 if (not priced or spec.free_tier) else list_usd
        summary.roles.append(RoleCost(row.role, row.model, row.requests, row.input_tokens,
                                      row.output_tokens, list_usd, paid))
    return summary


def monthly_budget_reached(conn: sqlite3.Connection, cfg: Config) -> bool:
    """Fiilen ödenen tutar aylık bütçeye ulaştı mı. Ücretli roller o zaman çağrılmaz."""
    return month_summary(conn, cfg).paid_tl >= cfg.models.limits.monthly_budget_tl


def budget_warning_due(conn: sqlite3.Connection, cfg: Config) -> bool:
    limits = cfg.models.limits
    return month_summary(conn, cfg).paid_tl >= limits.monthly_budget_tl * limits.budget_warn_ratio


async def throttle(role: str, rpm: float) -> None:
    """Rolün son çağrısından bu yana 60 / rpm saniye geçmediyse bekler."""
    last = _last_call.get(role)
    if last is not None:
        wait = 60.0 / rpm - (timeutil.now() - last).total_seconds()
        if wait > 0:
            await timeutil.sleep(wait)
    _last_call[role] = timeutil.now()
