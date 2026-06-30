"""Guarded SQL retriever over the DuckDB freight warehouse.

The LLM proposes SQL from the question; `guard_sql` (sqlglot) enforces a single
read-only SELECT with an auto-LIMIT and no filesystem functions BEFORE execution.
Results become citations. With the stub LLM (no real text-to-SQL), a deterministic
template handles the most common ops question (best on-time rate by carrier/lane),
so the slice runs end-to-end offline.
"""

from __future__ import annotations

import re

import duckdb

from atlas.domain.guardrails import SQLGuardError, guard_sql
from atlas.domain.models import Citation
from atlas.domain.ports import LLM

_SCHEMA = (
    "TABLE shipments(shipment_id INT, carrier TEXT, origin TEXT, destination TEXT, "
    "equipment TEXT, ship_date DATE, transit_hours DOUBLE, on_time BOOLEAN, "
    "cost_usd DOUBLE, distance_miles INT)"
)

_LANE_RE = re.compile(r"([A-Z][a-z]+)\s+(?:to|->|-)\s+([A-Z][a-z]+)")


def _template_sql(query: str) -> str:
    """Deterministic fallback SQL for the canonical on-time-by-carrier question."""
    where = ""
    m = _LANE_RE.search(query)
    if m:
        origin, dest = m.group(1), m.group(2)
        where = f"WHERE origin = '{origin}' AND destination = '{dest}'"
    return (
        "SELECT carrier, "
        "ROUND(AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 3) AS on_time_rate, "
        "COUNT(*) AS shipments "
        f"FROM shipments {where} "
        "GROUP BY carrier HAVING COUNT(*) >= 5 ORDER BY on_time_rate DESC"
    )


def _extract_sql(text: str) -> str:
    fenced = re.search(r"```(?:sql)?\s*(.+?)```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced.group(1).strip()
    return text.strip()


class SQLRetriever:
    """Implements the Retriever port via guarded text-to-SQL over DuckDB."""

    def __init__(self, llm: LLM, warehouse_path: str, model: str, *, use_llm_sql: bool = False):
        self._llm = llm
        self._path = warehouse_path
        self._model = model
        self._use_llm_sql = use_llm_sql

    def _propose_sql(self, query: str) -> str:
        if not self._use_llm_sql:
            return _template_sql(query)
        prompt = (
            f"Schema:\n{_SCHEMA}\n\n"
            f"Write ONE read-only DuckDB SELECT to answer: {query}\n"
            "Return only SQL."
        )
        result = self._llm.complete(prompt, model=self._model, system="You write safe SQL.")
        sql = _extract_sql(result.text)
        # If the model produced nothing usable, fall back to the template.
        return sql or _template_sql(query)

    def retrieve(self, query: str, *, k: int = 4) -> list[Citation]:
        raw_sql = self._propose_sql(query)
        try:
            safe_sql = guard_sql(raw_sql, max_limit=max(k, 50))
        except SQLGuardError:
            # Untrusted SQL rejected — fall back to the trusted template, still guarded.
            safe_sql = guard_sql(_template_sql(query), max_limit=max(k, 50))

        con = duckdb.connect(self._path, read_only=True)
        try:
            cursor = con.execute(safe_sql)
            cols = [d[0] for d in cursor.description]
            rows = cursor.fetchall()
        finally:
            con.close()

        out = []
        for i, row in enumerate(rows[:k]):
            record = ", ".join(f"{c}={v}" for c, v in zip(cols, row, strict=True))
            out.append(
                Citation(
                    source_id=f"sql:shipments:row{i}",
                    source_type="sql",
                    snippet=record,
                    score=1.0 - i * 0.01,
                )
            )
        return out
