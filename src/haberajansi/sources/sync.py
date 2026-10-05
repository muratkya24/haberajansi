"""sources.yaml içeriğinin veritabanına eşitlenmesi (docs/03 bölüm 1, eşitleme kuralı)."""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass, field

from haberajansi import db
from haberajansi.config import SourceSpec
from haberajansi.db import repo_sources


@dataclass
class SyncReport:
    added: list[str] = field(default_factory=list)
    updated: dict[str, list[str]] = field(default_factory=dict)
    unchanged: int = 0

    @property
    def changed(self) -> bool:
        return bool(self.added or self.updated)


def sync_sources(conn: sqlite3.Connection, specs: Sequence[SourceSpec]) -> SyncReport:
    """Dosyadaki kaynakları ekler ya da günceller. Dosyadan silinen kaynak veritabanında kalır."""
    report = SyncReport()
    with db.transaction(conn):
        for spec in specs:
            existing = repo_sources.get_by_key(conn, spec.key)
            if existing is None:
                repo_sources.insert(conn, spec)
                report.added.append(spec.key)
                continue
            changed = repo_sources.update_from_spec(conn, existing, spec)
            if changed:
                report.updated[spec.key] = changed
            else:
                report.unchanged += 1
    return report
