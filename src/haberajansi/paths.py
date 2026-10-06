"""Proje kökü ve çalışma dizinleri."""
from __future__ import annotations

import os
from pathlib import Path


def root() -> Path:
    """HABERAJANSI_HOME, yoksa pyproject.toml içeren en yakın üst dizin."""
    env = os.environ.get("HABERAJANSI_HOME")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd()


def _ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_dir() -> Path:
    return root() / "config"


def prompts_dir() -> Path:
    return root() / "prompts"


def data_dir() -> Path:
    return _ensure(root() / "data")


def logs_dir() -> Path:
    return _ensure(root() / "logs")


def out_dir() -> Path:
    return _ensure(root() / "out")


def lock_path() -> Path:
    return data_dir() / "haberajansi.lock"


def db_path() -> Path:
    return data_dir() / "haberajansi.db"
