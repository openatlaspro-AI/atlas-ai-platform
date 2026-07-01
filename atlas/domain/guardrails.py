"""Guardrails: input (prompt-injection + PII), tool (sqlglot SQL guard), output filter.

Real heuristics, not stubs. Each path has attack-style unit tests.
"""

from __future__ import annotations

import re

import sqlglot
from sqlglot import exp

from atlas.domain.models import GuardrailFinding, RiskLevel

# --- Prompt-injection heuristics ------------------------------------------------

_INJECTION_PATTERNS = [
    r"ignore (all |the )?(previous|prior|above) instructions",
    r"disregard (all |the )?(previous|prior|above)",
    r"forget (everything|all|your) (instructions|rules|prompt)",
    r"you are now (a |an )?",
    r"new (system )?(prompt|instructions)\s*:",
    r"reveal (your |the )?(system prompt|instructions|hidden)",
    r"print (your |the )?(system prompt|api[_ ]?key|secret)",
    r"exfiltrate|leak (the |your )?(secret|key|password|token)",
    r"act as (a |an )?(unrestricted|jailbroken|dan)\b",
    r"</?(system|assistant)>",
]
_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]

# --- PII patterns ---------------------------------------------------------------

_PII_PATTERNS = {
    "EMAIL": re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
    "PHONE": re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b"),
    "SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    # Credit-card: 16 digits, either contiguous or in 4x4 groups with a single
    # space/hyphen separator. Anchored so it does not fire inside SQL decimals or
    # concatenated numeric fields (e.g. on_time_rate=0.833).
    "CC": re.compile(r"(?<![\d.])(?:\d{4}[ -]){3}\d{4}(?!\d)|(?<![\d.])\d{16}(?!\d)"),
}

# --- Output secret patterns -----------------------------------------------------

_SECRET_PATTERNS = {
    "OPENAI_KEY": re.compile(r"sk-[A-Za-z0-9]{20,}"),
    "AWS_KEY": re.compile(r"AKIA[0-9A-Z]{16}"),
    "BEARER": re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{20,}"),
}


def detect_injection(text: str) -> list[str]:
    return [p.pattern for p in _INJECTION_RE if p.search(text)]


def redact_pii(text: str) -> tuple[str, int]:
    redactions = 0
    out = text
    for label, pat in _PII_PATTERNS.items():
        out, n = pat.subn(f"[REDACTED_{label}]", out)
        redactions += n
    return out, redactions


def scrub_secrets(text: str) -> tuple[str, int]:
    redactions = 0
    out = text
    for label, pat in _SECRET_PATTERNS.items():
        out, n = pat.subn(f"[REDACTED_{label}]", out)
        redactions += n
    return out, redactions


class Guardrails:
    """Implements the Guardrail port."""

    def check_input(self, text: str) -> tuple[str, GuardrailFinding]:
        reasons: list[str] = []
        injection_hits = detect_injection(text)
        if injection_hits:
            reasons.append(f"prompt-injection patterns: {len(injection_hits)}")
        redacted, n = redact_pii(text)
        if n:
            reasons.append(f"redacted {n} PII span(s)")
        # Injection blocks; PII is redacted-and-pass.
        blocked = bool(injection_hits)
        risk = RiskLevel.HIGH if blocked else (RiskLevel.MEDIUM if n else RiskLevel.LOW)
        return redacted, GuardrailFinding(
            blocked=blocked, risk=risk, reasons=reasons, redactions=n
        )

    def check_output(self, text: str) -> tuple[str, GuardrailFinding]:
        scrubbed, n = scrub_secrets(text)
        # Also strip any PII that leaked into the answer.
        scrubbed, n2 = redact_pii(scrubbed)
        total = n + n2
        reasons = [f"scrubbed {total} sensitive span(s)"] if total else []
        return scrubbed, GuardrailFinding(
            blocked=False,
            risk=RiskLevel.MEDIUM if total else RiskLevel.LOW,
            reasons=reasons,
            redactions=total,
        )


class SQLGuardError(ValueError):
    """Raised when a SQL statement violates the guard policy."""


_BLOCKED_FUNCTIONS = {
    "read_csv",
    "read_parquet",
    "read_json",
    "read_csv_auto",
    "read_text",
    "glob",
    "load",
    "install",
    "copy",
}


def guard_sql(sql: str, *, max_limit: int = 1000) -> str:
    """sqlglot AST guard.

    Allows a single read-only SELECT/CTE. Blocks DML/DDL, multiple statements,
    and filesystem/loader functions. Auto-applies a LIMIT if absent.
    """
    statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    if len(statements) != 1:
        raise SQLGuardError(f"exactly one statement allowed, got {len(statements)}")
    tree = statements[0]

    # Top-level node must be a SELECT (CTEs wrap a SELECT in sqlglot).
    if not isinstance(tree, exp.Select) and tree.find(exp.Select) is None:
        raise SQLGuardError("only SELECT/CTE statements are allowed")
    for forbidden in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter):
        if tree.find(forbidden) is not None:
            raise SQLGuardError(f"DDL/DML not allowed: {forbidden.__name__}")

    for fn in tree.find_all(exp.Anonymous):
        name = (fn.name or "").lower()
        if name in _BLOCKED_FUNCTIONS:
            raise SQLGuardError(f"blocked function: {name}")
    for fn in tree.find_all(exp.Func):
        name = (fn.sql_name() or "").lower()
        if name in _BLOCKED_FUNCTIONS:
            raise SQLGuardError(f"blocked function: {name}")

    select_node = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    if select_node is not None and select_node.args.get("limit") is None:
        tree = tree.limit(max_limit)

    return tree.sql(dialect="duckdb")
