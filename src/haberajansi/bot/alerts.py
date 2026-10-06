"""Model uyarıları: kota doldu, zincir düştü, ham bülten, anahtar sorunu, ücretli plan önerisi.

Her uyarı events tablosuna model_alert türüyle yazılır; aynı tür ve anahtar o yerel günde
(öneri için o haftada) yeniden gönderilmez (docs/04 bölüm 5.1, docs/05 bölüm 8).
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from haberajansi import log, timeutil
from haberajansi.bot import render
from haberajansi.bot.messenger import Messenger
from haberajansi.config import Config
from haberajansi.db import repo_misc
from haberajansi.db.repo_bulletins import Bulletin
from haberajansi.llm import health, usage

logger = log.get("bot")

EVENT = "model_alert"


@dataclass(frozen=True)
class Alert:
    kind: str          # quota | chain | raw | auth | upgrade | budget
    key: str           # model, sağlayıcı ya da boş
    text: str
    weekly: bool = False
    monthly: bool = False


def _already_sent(conn: sqlite3.Connection, alert: Alert) -> bool:
    since = (timeutil.month_start() if alert.monthly else timeutil.week_start() if alert.weekly
             else timeutil.day_start())
    rows = conn.execute("SELECT data FROM events WHERE type=? AND at >= ?", (EVENT, timeutil.iso(since)))
    for row in rows:
        data = json.loads(row["data"] or "{}")
        if data.get("kind") == alert.kind and data.get("key") == alert.key:
            return True
    return False


def candidates(conn: sqlite3.Connection, cfg: Config, bulletin: Bulletin | None = None) -> list[Alert]:
    """Bugünün durumuna göre gönderilebilecek uyarılar; tekrar denetimi yapılmamış halde."""
    alerts: list[Alert] = []
    for hit in health.quota_today(conn, cfg):
        alerts.append(Alert("quota", hit.model, render.alert_quota(
            hit.model, timeutil.to_local(hit.at), hit.calls, hit.fallback_model, backup_only=hit.backup_only)))
    unanswered = health.unanswered_today(conn)
    raw_reason = bulletin.stats.get("model_unavailable") if bulletin is not None else None
    if raw_reason:
        alerts.append(Alert("raw", "", render.alert_raw(str(raw_reason))))
    else:
        # Ham bülten zaten "model yok" demektir; ayrıca zincir uyarısı gönderilmez.
        failed = next((u for u in unanswered if not u.auth), None)
        if failed is not None:
            alerts.append(Alert("chain", "", render.alert_chain(failed.task, failed.role, failed.reason)))
    for provider in dict.fromkeys(u.provider for u in unanswered if u.auth):
        spec = cfg.models.providers.get(provider)
        env = spec.api_key_env if spec else None
        missing = any(u.auth and u.provider == provider and "anahtar yok" in u.reason for u in unanswered)
        alerts.append(Alert("auth", provider, render.alert_auth(provider, env or "API anahtarı", missing=missing)))
    limits = cfg.models.limits
    days = health.quota_days(conn, limits.upgrade_hint_window_days)
    if len(days) >= limits.upgrade_hint_days:
        models = sorted({model for hit in days.values() for model in hit})
        alerts.append(Alert("upgrade", "", render.alert_upgrade(
            len(days), limits.upgrade_hint_window_days, models, health.upgrade_estimate_tl(conn, cfg),
            limits.monthly_budget_tl), weekly=True))
    if usage.budget_warning_due(conn, cfg):
        # Fiilen ödenen tutar bütçenin uyarı oranını geçti (docs/01 D2); ayda bir kez.
        alerts.append(Alert("budget", "", render.alert_budget(usage.month_summary(conn, cfg).paid_tl,
                                                              limits.monthly_budget_tl), monthly=True))
    return alerts


def due(conn: sqlite3.Connection, cfg: Config, bulletin: Bulletin | None = None) -> list[Alert]:
    """Vadesi gelen, bu dönemde henüz gönderilmemiş uyarılar."""
    return [alert for alert in candidates(conn, cfg, bulletin) if not _already_sent(conn, alert)]


async def send_due(conn: sqlite3.Connection, cfg: Config, messenger: Messenger | None,
                   bulletin: Bulletin | None = None) -> list[Alert]:
    """Hat bittikten sonra ve soru yanıtlamada çağrılır. Kuru çalıştırmada ve Messenger yokken göndermez."""
    if messenger is None or (bulletin is not None and bulletin.dry_run):
        return []
    sent = []
    for alert in due(conn, cfg, bulletin):
        try:
            await messenger.send(alert.text)
        except Exception as exc:
            logger.warning("model uyarısı gönderilemedi (%s): %s", alert.kind, type(exc).__name__)
            continue
        repo_misc.add_event(conn, EVENT, ref_type="bulletin" if bulletin else None,
                            ref_id=bulletin.id if bulletin else None, data={"kind": alert.kind, "key": alert.key})
        sent.append(alert)
    return sent
