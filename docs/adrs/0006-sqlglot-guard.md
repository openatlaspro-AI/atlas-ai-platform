# ADR-0006: sqlglot AST guard for all LLM/tool-generated SQL

**Status:** Accepted · **Date:** 2026-06-30

## Context

The data route lets an LLM (or an MCP-style tool caller) produce SQL that runs
against the DuckDB warehouse. LLM-authored SQL is untrusted input: it could
attempt DML/DDL, multi-statement injection, or DuckDB's filesystem loader
functions (`read_csv`, `read_parquet`, `glob`, `install`, …) to exfiltrate or
tamper.

## Decision

Every query passes `guard_sql` **before execution**. Using the sqlglot AST (not
regex), the guard enforces: exactly one statement; a read-only `SELECT`/CTE (no
Insert/Update/Delete/Drop/Create/Alter nodes); no blocked filesystem/loader
functions; and an auto-applied `LIMIT` when absent. DuckDB is also opened
`read_only=True` as defense in depth. Untrusted SQL that fails the guard falls
back to a trusted, still-guarded template.

## Rejected alternatives

- **Regex/keyword blocklist.** Trivially bypassed (comments, casing, nested
  subqueries, unicode). AST parsing understands structure; blocklists guess at it.
- **Trust the LLM / prompt it to "only write SELECT".** Prompt instructions are
  not a security boundary.
- **A locked-down DB user with SELECT-only grants.** Good and complementary, but
  DuckDB's embedded model makes per-role grants awkward, and it wouldn't stop
  loader-function file reads. The AST guard is portable across engines and lives
  in the domain, so it's unit-tested with attack inputs independent of any DB.

## Consequences

- (+) DDL/DML, multi-statement, and filesystem-function attacks are rejected and
  unit-tested; the guarded tool returns a structured rejection rather than
  executing.
- (+) Same guard protects both the SQL *retriever* and the MCP *tool* — one seam.
- (−) The guard is conservative (SELECT/CTE only). By design; write paths are out
  of scope for a read-only analyst workload.
