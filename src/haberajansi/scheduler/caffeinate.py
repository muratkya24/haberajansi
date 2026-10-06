"""Hat çalışırken Mac'in boşta uykuya geçmesini engeller (caffeinate). Güç ayarlarına dokunulmaz."""
from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from haberajansi import log

logger = log.get("scheduler")

BINARY = "caffeinate"
STOP_TIMEOUT_S = 2


@contextmanager
def keep_awake(*, which: Callable[[str], str | None] = shutil.which,
               popen: Callable[..., Any] = subprocess.Popen) -> Iterator[Any]:
    """Blok süresince `caffeinate -i -w <pid>` çalıştırır; ikili yoksa hiçbir şey yapmaz.

    -i yalnızca boşta uykuyu engeller (kapak kapanınca Mac yine uyur); -w sürecimiz ölürse
    caffeinate'in de kendiliğinden kapanmasını sağlar.
    """
    path = which(BINARY)
    process = None
    if path is not None:
        try:
            process = popen([path, "-i", "-w", str(os.getpid())],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            logger.warning("caffeinate başlatılamadı: %s", exc)
    try:
        yield process
    finally:
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=STOP_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                process.kill()
