"""OpenRouter model listesi (docs/03 bölüm 2.7). Haftada bir kopyası alınır."""
from __future__ import annotations

from typing import Any

from haberajansi.sources.base import FetchError
from haberajansi.sources.http import HttpClient

PROVIDER = "openrouter"
MODEL_URL = "https://openrouter.ai/{id}"


def _price(value: Any) -> float | None:
    """Token başına dolar (metin olarak gelir). Okunamayan ya da eksi değer None."""
    try:
        price = float(value)
    except (TypeError, ValueError):
        return None
    return price if price >= 0 else None


def parse(payload: Any) -> list[dict[str, Any]]:
    """Listeden saklanan alanlar: id, name, created, context_length, prompt, completion."""
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise FetchError("model listesi beklenen biçimde değil")
    models = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        pricing = row.get("pricing") or {}
        models.append({"id": str(row["id"]), "name": row.get("name") or str(row["id"]),
                       "created": row.get("created"), "context_length": row.get("context_length"),
                       "prompt": _price(pricing.get("prompt")), "completion": _price(pricing.get("completion"))})
    if not models:
        raise FetchError("model listesi boş")
    return models


async def fetch(http: HttpClient, url: str) -> list[dict[str, Any]]:
    return parse((await http.get(url)).json())
