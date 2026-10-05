"""Kullanıcıya görünen bütün metin şablonları. Başka modül Telegram metni üretmez."""
from __future__ import annotations

import html
from collections.abc import Sequence


def esc(text: object) -> str:
    """Dinamik metni HTML olarak kaçırır (&, <, >)."""
    return html.escape(str(text), quote=False)


def notice_sources_failed_now(count: int) -> str:
    """Bu çalıştırmada çekilemeyen kaynak sayısı (docs/01 D3)."""
    return f"Bugün {count} kaynak çekilemedi, bülten eldekilerle hazırlandı."


def notice_sources_broken(names: Sequence[str], days: int) -> str:
    """Günlerdir yanıt vermeyen kaynaklar (docs/05 bölüm 3.1)."""
    listed = ", ".join(names)
    return f"{len(names)} kaynak {days} gündür yanıt vermiyor ({listed})."


def bulletin_failed(reason: str) -> str:
    """Bülten üç kez hazırlanamadığında gönderilen tek mesaj (docs/05 bölüm 8)."""
    return f"Bugünkü bülteni hazırlayamadım: {esc(reason)}. /bulten ile yeniden deneyebilirsin."
