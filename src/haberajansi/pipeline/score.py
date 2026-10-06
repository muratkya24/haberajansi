"""Popülerlik, tazelik ve puan formülü (docs/01 Ö3). Katsayılar settings.yaml içindedir."""
from __future__ import annotations

import math
import sqlite3
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from haberajansi import timeutil
from haberajansi.config import ScoringSettings
from haberajansi.db import repo_items, repo_stories

# Farklı kaynak sayısının popülerlik değeri; 5 ve üstü en büyük değeri alır.
SOURCE_COUNT_VALUES = {1: 0.0, 2: 3.0, 3: 5.0, 4: 6.5}
SOURCE_COUNT_MAX = 8.0
OTHER_SIGNAL_BONUS = 0.5
POPULARITY_MAX = 10.0


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def signals_of(items: Sequence[sqlite3.Row]) -> dict[str, float]:
    """Haberin ham sinyalleri: kaynak sayısı, en yüksek Hacker News puanı, en iyi Reddit sırası, HF oyu."""
    signals: dict[str, float] = {"sources": len({i["source_id"] for i in items})}
    for item in items:
        extra = repo_items.extra_of(item)
        if extra.get("hn_points") is not None:
            signals["hn_points"] = max(signals.get("hn_points", 0), extra["hn_points"])
        if extra.get("reddit_rank") is not None:
            signals["reddit_rank"] = min(signals.get("reddit_rank", 10**6), extra["reddit_rank"])
        if extra.get("hf_upvotes") is not None:
            signals["hf_upvotes"] = max(signals.get("hf_upvotes", 0), extra["hf_upvotes"])
    return signals


def popularity(signals: dict[str, float]) -> float:
    """Sinyallerin en büyüğü, artı sıfırdan büyük diğer her sinyal için 0,5 (en çok 10)."""
    values = [SOURCE_COUNT_VALUES.get(int(signals.get("sources", 1)), SOURCE_COUNT_MAX)]
    hn = signals.get("hn_points")
    if hn:
        values.append(_clamp(2.2 * math.log(hn / 20), 0, 10) if hn > 0 else 0.0)
    rank = signals.get("reddit_rank")
    if rank:
        values.append(6.0 if rank <= 3 else 4.0 if rank <= 10 else 2.0)
    votes = signals.get("hf_upvotes")
    if votes:
        values.append(_clamp(2.0 * math.log(votes / 10), 0, 8) if votes > 0 else 0.0)
    positive = [v for v in values if v > 0]
    if not positive:
        return 0.0
    return min(POPULARITY_MAX, max(positive) + OTHER_SIGNAL_BONUS * (len(positive) - 1))


def freshness(age_hours: float, scoring: ScoringSettings) -> float:
    """24 saatten yeni 1,0; 72 saatte 0'a doğrusal iner."""
    full, zero = scoring.freshness_full_hours, scoring.freshness_zero_hours
    if age_hours <= full:
        return 1.0
    if age_hours >= zero:
        return 0.0
    return (zero - age_hours) / (zero - full)


def combine(scoring: ScoringSettings, *, relevance: float, popularity_value: float, source_weight: float,
            focus: bool, feedback: float, freshness_value: float) -> tuple[float, dict[str, float]]:
    """Puan ve parçaları."""
    parts = {
        "relevance": scoring.w_relevance * relevance,
        "popularity": scoring.w_popularity * popularity_value,
        "source": (source_weight - 1.0) * scoring.source_term_scale,
        "focus": scoring.focus_boost if focus else 0.0,
        "feedback": _clamp(feedback, -scoring.feedback.total_clip, scoring.feedback.total_clip),
        "freshness": scoring.w_freshness * freshness_value,
    }
    return round(sum(parts.values()), 4), {k: round(v, 4) for k, v in parts.items()}


def tag_weights(conn: sqlite3.Connection) -> dict[str, float]:
    return {r["tag"]: r["weight"] for r in conn.execute("SELECT tag, weight FROM tag_weights")}


def score_story(story: sqlite3.Row, items: Sequence[sqlite3.Row], scoring: ScoringSettings, *,
                focus_tags: Sequence[str], weights: dict[str, float],
                now: datetime | None = None) -> tuple[float, float, dict[str, Any]]:
    """(popülerlik, puan, score_parts) döndürür."""
    now = now or timeutil.now()
    main = next((i for i in items if i["id"] == story["canonical_item_id"]), items[0])
    signals = signals_of(items)
    pop = popularity(signals)
    story_tags = repo_stories.tags_of(story)
    published = timeutil.parse_iso(main["published_at"]) or timeutil.parse_iso(story["created_at"]) or now
    age_hours = max(0.0, (now - published).total_seconds() / 3600)
    feedback = sum(weights.get(tag, 0.0) for tag in story_tags) + (main["source_feedback"] or 0.0)
    # Deneme süresindeki kaynağın ağırlığı biraz düşük uygulanır (docs/03 bölüm 4).
    penalty = scoring.trial_weight_penalty if main["source_status"] == "trial" else 0.0
    score, parts = combine(
        scoring, relevance=float(story["relevance"] or 0), popularity_value=pop,
        source_weight=main["source_weight"] - penalty, focus=bool(set(story_tags) & set(focus_tags)),
        feedback=feedback, freshness_value=freshness(age_hours, scoring))
    result: dict[str, Any] = {**parts, **{k: v for k, v in signals.items()}}
    # Teslim anındaki sinyaller "yeniden yükselme" kuralı için saklanır; yeniden puanlamada korunur.
    delivered = repo_stories.json_field(story, "score_parts").get("delivered")
    if delivered:
        result["delivered"] = delivered
    return round(pop, 4), score, result
