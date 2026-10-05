"""Etiket sözlüğü ve odak etiketleri (docs/01 Ö4)."""
from __future__ import annotations

import sqlite3

from haberajansi.config import Config, TagSpec
from haberajansi.db import repo_misc


def dictionary(conn: sqlite3.Connection, cfg: Config) -> list[TagSpec]:
    """config/tags.yaml ve kullanıcının sonradan eklediği etiketler."""
    tags = list(cfg.tags)
    known = {t.key for t in tags}
    for extra in repo_misc.get_setting(conn, "extra_tags", []) or []:
        key = extra.get("key") if isinstance(extra, dict) else str(extra)
        if key and key not in known:
            tags.append(TagSpec(key=key, label=(extra.get("label") if isinstance(extra, dict) else None) or key))
            known.add(key)
    return tags


def prompt_lines(tags: list[TagSpec]) -> str:
    """İstemlerdeki {{etiket_sozlugu}}: satır başına "- anahtar: ipucu"."""
    return "\n".join(f"- {t.key}: {t.hint or t.label}" for t in tags)


def focus_tags(conn: sqlite3.Connection) -> list[str]:
    return list(repo_misc.get_setting(conn, "focus_tags", []) or [])


def labels(conn: sqlite3.Connection, cfg: Config) -> dict[str, str]:
    return {t.key: t.label for t in dictionary(conn, cfg)}
