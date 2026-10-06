"""llm_calls tablosu: her model denemesinin kaydı ve sayaç sorguları."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from haberajansi import timeutil

# Sahte sağlayıcının çağrıları kota ve maliyet hesabına girmez.
FAKE_PROVIDER = "fake"


@dataclass
class UsageRow:
    role: str
    provider: str
    model: str
    requests: int
    input_tokens: int
    output_tokens: int


def insert_call(conn: sqlite3.Connection, *, task: str, role: str, provider: str, model: str,
                status: str, attempt: int = 1, input_tokens: int | None = None,
                output_tokens: int | None = None, duration_ms: int | None = None,
                error: str | None = None, bulletin_id: int | None = None, estimated: bool = False,
                primary_role: str | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO llm_calls(at, task, role, provider, model, input_tokens, output_tokens, duration_ms, "
        "status, attempt, error, bulletin_id, estimated, primary_role) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (timeutil.iso(), task, role, provider, model, input_tokens, output_tokens, duration_ms,
         status, attempt, (error or None) and error[:500], bulletin_id, int(estimated), primary_role),
    )
    return int(cur.lastrowid)


def usage_between(conn: sqlite3.Connection, start: str, end: str, *, role: str | None = None) -> UsageRow:
    """Aralıktaki gerçek çağrıların toplamı. 'budget' satırları çağrı değildir, sayılmaz."""
    sql = ("SELECT COUNT(*) AS n, COALESCE(SUM(input_tokens), 0) AS i, COALESCE(SUM(output_tokens), 0) AS o "
           "FROM llm_calls WHERE at >= ? AND at < ? AND status != 'budget' AND provider != ?")
    params: list[object] = [start, end, FAKE_PROVIDER]
    if role is not None:
        sql += " AND role = ?"
        params.append(role)
    row = conn.execute(sql, params).fetchone()
    return UsageRow(role or "", "", "", int(row["n"]), int(row["i"]), int(row["o"]))


def usage_by_role(conn: sqlite3.Connection, start: str, end: str) -> list[UsageRow]:
    rows = conn.execute(
        "SELECT role, provider, model, COUNT(*) AS n, COALESCE(SUM(input_tokens), 0) AS i, "
        "COALESCE(SUM(output_tokens), 0) AS o FROM llm_calls "
        "WHERE at >= ? AND at < ? AND status != 'budget' AND provider != ? "
        "GROUP BY role, provider, model ORDER BY role, model",
        (start, end, FAKE_PROVIDER),
    ).fetchall()
    return [UsageRow(r["role"], r["provider"], r["model"], int(r["n"]), int(r["i"]), int(r["o"])) for r in rows]


def quota_hit(conn: sqlite3.Connection, provider: str, model: str, start: str, end: str) -> bool:
    """Aralıkta bu model için günlük kota hatası alındı mı."""
    row = conn.execute(
        "SELECT 1 FROM llm_calls WHERE at >= ? AND at < ? AND status = 'quota_day' AND provider = ? AND model = ? "
        "LIMIT 1", (start, end, provider, model)).fetchone()
    return row is not None
