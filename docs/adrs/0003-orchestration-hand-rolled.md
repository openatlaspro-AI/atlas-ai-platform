# ADR-0003: Hand-rolled orchestration in Phase 1 (LangGraph as a documented seam)

**Status:** Accepted · **Date:** 2026-06-30

## Context

The slice's control flow is linear with one bounded retry loop:
guard → route → gather → synth → critic (retry ≤ 2) → guard → finalize.
LangGraph and `langchain-core` are installed and are the intended substrate for
the *multi-agent* topology in later phases.

## Decision

Implement the Phase-1 orchestrator as **plain, explicit Python** in
`atlas/domain/orchestrator.py`, depending only on ports and injected callables.
Keep LangGraph as the adopted engine for the Phase-2 multi-agent graph, wired
behind the same `Orchestrator` seam.

## Rejected alternatives

- **LangGraph now for the linear slice.** Rejected: for a single linear path with
  one retry, a graph framework adds indirection and a heavier mental model
  without buying anything. It would also drag framework types toward the core,
  weakening ADR-0001. The value of LangGraph is real branching/parallel agents —
  a Phase-2 concern.
- **A generic workflow engine (Temporal/Prefect).** Overkill for in-process,
  sub-second steps; operational weight with no Phase-1 payoff.

## Consequences

- (+) The core is trivially readable and unit-testable, including the retry and
  low-confidence paths, with no framework in the test.
- (+) Deterministic behavior under the stub adapter → reliable integration test.
- (−) When multi-agent graphs arrive, this orchestrator becomes one of several
  orchestration strategies behind the same entry point. That refactor is planned,
  not accidental (ATLAS_VISION Phase 2).
