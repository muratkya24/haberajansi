"""Tek örnek kilidi: data/haberajansi.lock dosyasına fcntl.flock ile alınır."""
from __future__ import annotations

import fcntl
import os
from pathlib import Path
from typing import IO

from haberajansi import paths


class AlreadyRunning(Exception):
    """Başka bir haberajansi süreci çalışıyor."""


class InstanceLock:
    """Süreç yaşadığı sürece tutulan kilit. Süreç ölürse işletim sistemi kendiliğinden bırakır."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or paths.lock_path()
        self._file: IO[str] | None = None

    def acquire(self) -> bool:
        if self._file is not None:
            return True
        handle = open(self.path, "a+", encoding="utf-8")
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        handle.seek(0)
        handle.truncate()
        handle.write(str(os.getpid()))
        handle.flush()
        self._file = handle
        return True

    def release(self) -> None:
        if self._file is None:
            return
        fcntl.flock(self._file.fileno(), fcntl.LOCK_UN)
        self._file.close()
        self._file = None

    def __enter__(self) -> InstanceLock:
        if not self.acquire():
            raise AlreadyRunning("haberajansi zaten çalışıyor")
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


def is_held(path: Path | None = None) -> bool:
    """Kilit şu an başka bir süreçte mi (kendimiz almadan denetler)."""
    probe = InstanceLock(path)
    if probe.acquire():
        probe.release()
        return False
    return True
