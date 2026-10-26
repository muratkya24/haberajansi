"""Kaynak türünden çekiciye eşleme."""
from __future__ import annotations

from collections.abc import Callable

from haberajansi.sources.base import Fetcher

_FACTORIES: dict[str, Callable[[], Fetcher]] = {}
_instances: dict[str, Fetcher] = {}


def register(kind: str) -> Callable[[Callable[[], Fetcher]], Callable[[], Fetcher]]:
    """Çekici sınıfını tür adına bağlar: @register("rss")."""
    def decorator(factory: Callable[[], Fetcher]) -> Callable[[], Fetcher]:
        _FACTORIES[kind] = factory
        return factory
    return decorator


def _load_all() -> None:
    # Çekici modülleri içe aktarılınca kendilerini kaydeder.
    from haberajansi.sources import hackernews, hf_papers, reddit, rss, sitemap, youtube  # noqa: F401


def get_fetcher(kind: str) -> Fetcher | None:
    """Türün çekicisi. Henüz çekicisi olmayan tür için None."""
    # Tek bir çekici modülü başka yoldan içe aktarılmış olabilir; eksik tür için hepsi yüklenir.
    if kind not in _FACTORIES:
        _load_all()
    if kind not in _FACTORIES:
        return None
    if kind not in _instances:
        _instances[kind] = _FACTORIES[kind]()
    return _instances[kind]


def kinds() -> list[str]:
    _load_all()
    return sorted(_FACTORIES)
