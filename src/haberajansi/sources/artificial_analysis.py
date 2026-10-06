"""Artificial Analysis zekâ endeksi (docs/03 bölüm 2.7). Yalnızca kullanıcı anahtar koyduysa çalışır.

Resmî belge (artificialanalysis.ai/data-api/docs, 6 Ekim 2026): GET .../api/v2/language/models/free,
anahtar `x-api-key` başlığında; yanıt {"data": [...], "pagination": {"has_more": ...}}; ücretsiz katman
günde 100 istek; veriyi gösterirken kaynak belirtmek şart.
"""
from __future__ import annotations

from typing import Any

from haberajansi.sources.base import FetchError
from haberajansi.sources.http import HttpClient

PROVIDER = "artificial_analysis"
KEY_HEADER = "x-api-key"
MAX_PAGES = 5


def parse(payload: Any) -> list[dict[str, Any]]:
    """Zekâ endeksi olan modeller: name, creator, index."""
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise FetchError("yanıt beklenen biçimde değil")
    models = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        index = (row.get("evaluations") or {}).get("artificial_analysis_intelligence_index")
        if row.get("name") and isinstance(index, (int, float)):
            models.append({"name": str(row["name"]), "creator": (row.get("model_creator") or {}).get("name") or "",
                           "index": float(index)})
    return models


async def fetch(http: HttpClient, url: str, api_key: str) -> list[dict[str, Any]]:
    """Bütün sayfaları okur (en çok MAX_PAGES). Anahtar yalnızca istek başlığında taşınır."""
    models: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        payload = (await http.get(url, params={"page": page} if page > 1 else None,
                                  headers={KEY_HEADER: api_key})).json()
        models += parse(payload)
        if not (isinstance(payload.get("pagination"), dict) and payload["pagination"].get("has_more")):
            break
    if not models:
        raise FetchError("zekâ endeksi olan model yok")
    return models
