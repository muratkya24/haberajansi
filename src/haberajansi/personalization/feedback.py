"""Oylardan öğrenme: oy, haberin etiketlerinin ve ana kaynağının ağırlığını değiştirir (docs/01 Ö6).

Ağırlıklar yalnızca sıralamayı etkiler; olumsuz oy hiçbir haberi ya da kaynağı listeden çıkarmaz.
"""
from __future__ import annotations

import sqlite3

from haberajansi import db, log, timeutil
from haberajansi.config import Config
from haberajansi.db import repo_misc, repo_stories

logger = log.get("feedback")

DECAY_KEY = "last_decay_week"


def _clip(value: float, limit: float) -> float:
    return round(max(-limit, min(limit, value)), 4)


def apply_vote(conn: sqlite3.Connection, cfg: Config, story_id: int, previous: int, new: int) -> None:
    """Oyun etkisini ağırlıklara işler. Oy değiştiyse önce eski oyun etkisi geri alınır (fark uygulanır)."""
    delta = new - previous
    story = repo_stories.get(conn, story_id)
    if not delta or story is None:
        return
    settings = cfg.settings.scoring.feedback
    now = timeutil.iso()
    with db.transaction(conn):
        for tag in dict.fromkeys(repo_stories.tags_of(story)):
            row = conn.execute("SELECT weight FROM tag_weights WHERE tag=?", (tag,)).fetchone()
            weight = _clip((row["weight"] if row else 0.0) + delta * settings.tag_step, settings.tag_clip)
            conn.execute("INSERT INTO tag_weights(tag, weight, updated_at) VALUES(?, ?, ?) "
                         "ON CONFLICT(tag) DO UPDATE SET weight=excluded.weight, updated_at=excluded.updated_at",
                         (tag, weight, now))
        source = conn.execute("SELECT s.id, s.feedback_adj FROM items i JOIN sources s ON s.id = i.source_id "
                              "WHERE i.id=?", (story["canonical_item_id"],)).fetchone()
        if source is not None:
            adj = _clip(source["feedback_adj"] + delta * settings.source_step, settings.source_clip)
            conn.execute("UPDATE sources SET feedback_adj=? WHERE id=?", (adj, source["id"]))


def decay_if_due(conn: sqlite3.Connection, cfg: Config) -> bool:
    """Haftada bir kez bütün ağırlıkları weekly_decay ile çarpar. Uyguladıysa True.

    İlk çalıştırmada yalnızca hafta kaydedilir: henüz sönecek bir şey öğrenilmemiştir.
    """
    week = timeutil.week_key()
    last = repo_misc.get_setting(conn, DECAY_KEY)
    if last == week:
        return False
    with db.transaction(conn):
        repo_misc.set_setting(conn, DECAY_KEY, week)
        if last is None:
            return False
        factor = cfg.settings.scoring.feedback.weekly_decay
        conn.execute("UPDATE tag_weights SET weight=ROUND(weight * ?, 4), updated_at=? WHERE weight != 0",
                     (factor, timeutil.iso()))
        conn.execute("UPDATE sources SET feedback_adj=ROUND(feedback_adj * ?, 4) WHERE feedback_adj != 0", (factor,))
    logger.info("ağırlıklar söndürüldü (%s, çarpan %s)", week, factor)
    return True
