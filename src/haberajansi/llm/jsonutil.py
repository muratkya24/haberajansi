"""Model yanıtından JSON çıkarma: kod çiti, baştaki ve sondaki açıklama ayıklanır."""
from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"```(?:json|JSON)?\s*\n?(.*?)```", re.S)
_decoder = json.JSONDecoder()


def _first_value(text: str) -> Any:
    """Metindeki ilk geçerli JSON nesnesi ya da listesi. Yoksa ValueError."""
    for match in re.finditer(r"[{\[]", text):
        try:
            value, _ = _decoder.raw_decode(text, match.start())
        except json.JSONDecodeError:
            continue
        return value
    raise ValueError("yanıtta JSON bulunamadı")


def extract_json(text: str) -> Any:
    if not text or not text.strip():
        raise ValueError("yanıt boş")
    stripped = text.strip()
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    for fenced in _FENCE.findall(stripped):
        try:
            return _first_value(fenced)
        except ValueError:
            continue
    return _first_value(stripped)
