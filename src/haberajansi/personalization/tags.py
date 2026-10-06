"""Etiket sözlüğü ve odak etiketleri (docs/01 Ö4)."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter

from haberajansi.config import Config, TagSpec
from haberajansi.db import repo_misc

_TR_ASCII = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_NON_SLUG = re.compile(r"[^a-z0-9]+")
SLUG_MAX = 40


def slug(text: str) -> str:
    """Etiket anahtarı: küçük harf, Türkçe harfler sadeleşir, ayraç tire."""
    lowered = text.strip().replace("İ", "i").replace("I", "ı").lower().translate(_TR_ASCII)
    return _NON_SLUG.sub("-", lowered).strip("-")[:SLUG_MAX].strip("-")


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


def set_focus(conn: sqlite3.Connection, keys: list[str]) -> None:
    repo_misc.set_setting(conn, "focus_tags", keys)


def toggle_focus(conn: sqlite3.Connection, cfg: Config, key: str) -> bool:
    """Odak etiketini aç-kapa yapar, yeni durumu döndürür. Sözlükte olmayan anahtar LookupError."""
    order = [t.key for t in dictionary(conn, cfg)]
    if key not in order:
        raise LookupError(f"etiket yok: {key}")
    current = set(focus_tags(conn))
    on = key not in current
    current.symmetric_difference_update({key})
    set_focus(conn, [k for k in order if k in current])
    repo_misc.add_event(conn, "tag_toggle", data={"tag": key, "on": on})
    return on


def find(conn: sqlite3.Connection, cfg: Config, query: str) -> list[TagSpec]:
    """Yazılan sözcüğe uyan etiketler: önce tam anahtar, yoksa anahtar, ad ya da ipucunda geçenler."""
    wanted = query.strip().lstrip("#").lower()
    if not wanted:
        return []
    known = dictionary(conn, cfg)
    exact = [t for t in known if wanted in (t.key, slug(t.label), t.label.lower())]
    if exact:
        return exact[:1]
    return [t for t in known if wanted in t.key or wanted in t.label.lower() or wanted in t.hint.lower()]


def suggestions(conn: sqlite3.Connection, cfg: Config) -> list[tuple[str, str, int]]:
    """Modelin yeterince kez önerdiği, sözlükte olmayan konular: (anahtar, ad, kaç kez)."""
    known = {t.key for t in dictionary(conn, cfg)}
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for row in conn.execute("SELECT data FROM events WHERE type='tag_suggestion' ORDER BY id"):
        name = str(json.loads(row["data"]).get("tag") or "").strip()
        key = slug(name)
        if key and key not in known:
            counts[key] += 1
            names.setdefault(key, name)
    minimum = cfg.settings.personalization.tag_suggestion_min
    return [(key, names[key], n) for key, n in counts.most_common() if n >= minimum]


def add_suggested(conn: sqlite3.Connection, cfg: Config, key: str) -> TagSpec:
    """Önerilen etiketi sözlüğe ekler. Öneri listesinde değilse LookupError."""
    match = next((s for s in suggestions(conn, cfg) if s[0] == key), None)
    if match is None:
        raise LookupError(f"öneri yok: {key}")
    extra = list(repo_misc.get_setting(conn, "extra_tags", []) or [])
    extra.append({"key": key, "label": match[1]})
    repo_misc.set_setting(conn, "extra_tags", extra)
    repo_misc.add_event(conn, "tag_added", data={"tag": key})
    return TagSpec(key=key, label=match[1])
