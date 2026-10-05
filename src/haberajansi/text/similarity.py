"""Başlık benzerliği (difflib). Kümelemenin ikinci kademesi için."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

_NON_WORD = re.compile(r"[^\w\s]", re.U)
_WS = re.compile(r"\s+")


def normalize_title(title: str) -> str:
    """Küçük harf, noktalama atılmış, tek boşluklu başlık."""
    # Kaynakların çoğu İngilizce: "AI" ile "ai" eşleşsin diye I harfi i olur.
    text = title.replace("İ", "i").lower()
    return _WS.sub(" ", _NON_WORD.sub(" ", text)).strip()


def title_ratio(a: str, b: str) -> float:
    """Normalize edilmiş iki başlığın benzerliği, 0 ile 1 arası."""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def is_similar(a: str, b: str, threshold: float) -> bool:
    """Eşiği geçiyor mu? Ucuz üst sınırlar önce denenir."""
    if not a or not b:
        return False
    matcher = SequenceMatcher(None, a, b)
    return (matcher.real_quick_ratio() >= threshold and matcher.quick_ratio() >= threshold
            and matcher.ratio() >= threshold)
