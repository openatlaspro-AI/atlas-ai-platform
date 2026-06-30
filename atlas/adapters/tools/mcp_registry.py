"""MCP-style tool registry + a guarded SQL tool (analogous to databricks-mcp).

A `ToolRegistry` holds named tools; the gateway/orchestrator looks them up.
`GuardedSQLTool` exposes raw SQL execution but ALWAYS routes through the sqlglot
guard, so even a tool-calling LLM cannot run DDL/DML or touch the filesystem.
"""

from __future__ import annotations

import duckdb

from atlas.domain.guardrails import SQLGuardError, guard_sql


class GuardedSQLTool:
    """An MCP-style tool: run a read-only SELECT against the warehouse."""

    name = "freight_sql"
    description = (
        "Execute a single read-only SELECT against the freight shipments warehouse. "
        "DDL/DML and filesystem functions are blocked; results are auto-limited."
    )

    def __init__(self, warehouse_path: str, max_limit: int = 100):
        self._path = warehouse_path
        self._max_limit = max_limit

    def run(self, *, sql: str) -> dict:
        try:
            safe_sql = guard_sql(sql, max_limit=self._max_limit)
        except SQLGuardError as exc:
            return {"ok": False, "error": f"sql_guard_rejected: {exc}", "rows": []}
        con = duckdb.connect(self._path, read_only=True)
        try:
            cur = con.execute(safe_sql)
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
        finally:
            con.close()
        return {"ok": True, "sql": safe_sql, "columns": cols, "rows": rows}


class ToolRegistry:
    """Holds tools by name; the seam where MCP servers plug in (Phase 2)."""

    def __init__(self) -> None:
        self._tools: dict[str, object] = {}

    def register(self, tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str):
        return self._tools[name]

    def names(self) -> list[str]:
        return sorted(self._tools)
