"""Günlük kurulumu: dönen dosya ve konsol."""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from haberajansi import paths

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_configured = False


def setup_logging(*, console: bool = True, level: int = logging.INFO) -> None:
    """Kök günlükçüyü bir kez kurar. Gizli anahtarlar ve mesaj gövdeleri günlüğe yazılmaz."""
    global _configured
    if _configured:
        return
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    file_handler = RotatingFileHandler(
        paths.logs_dir() / "haberajansi.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter(_FORMAT))
    root_logger.addHandler(file_handler)
    if console:
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        stream.setLevel(logging.WARNING)
        root_logger.addHandler(stream)
    # İstek adreslerinde belirteç geçebilir (Telegram), bu yüzden kısılır.
    for noisy in ("httpx", "httpcore", "telegram", "htmldate", "courlan"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    # Ayıklayıcı her bozuk bağlantı için uyarı yazar; bunlar sayfanın sorunu, bizim değil.
    logging.getLogger("trafilatura").setLevel(logging.ERROR)
    # SDK her çağrıda aynı bilgi ve uyarı satırını yazar; yalnızca hatalar tutulur.
    logging.getLogger("google_genai").setLevel(logging.ERROR)
    _configured = True


def get(name: str) -> logging.Logger:
    return logging.getLogger(f"haberajansi.{name}")
