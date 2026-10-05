"""Abartı freni: çıktıdaki abartılı ifadelerin taranması (docs/04 bölüm 9)."""
from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

from haberajansi.llm import prompts

# Bu görevlerin çıktısı taranır.
HYPE_TASKS = ("brief", "skim_refine", "video", "weekly_summary")
# Tırnak içindeki alıntı kaynağın kendi sözüdür, eşleşme sayılmaz.
_QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”|«[^»]*»|„[^“”]*[“”]")


def turkish_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def find_hype(output: BaseModel | dict[str, Any] | str, words: list[str] | None = None) -> list[str]:
    """Çıktının metin alanlarında geçen abartılı ifadeler (ek almış halleriyle), liste sırasıyla."""
    data = output.model_dump() if isinstance(output, BaseModel) else output
    text = turkish_lower(_QUOTED.sub(" ", " \n ".join(_strings(data))))
    found = []
    for word in prompts.hype_words() if words is None else words:
        # Sözcük başında eşleşir, sonuna ek gelebilir: "devrim" → "devrimsel", "devrimi".
        if re.search(r"(?<![0-9a-zçğıöşü])" + re.escape(turkish_lower(word)), text):
            found.append(word)
    return found
