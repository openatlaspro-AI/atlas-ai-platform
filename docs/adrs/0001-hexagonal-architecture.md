# ADR-0001: Hexagonal (ports & adapters) over a layered monolith

**Status:** Accepted · **Date:** 2026-06-30

## Context

Atlas must let its LLM provider, retrieval backends, tools, and memory be swapped
without rewriting business logic, and it must run offline and deterministically
in CI. A conventional layered architecture (controllers → services →
repositories) tends to leak framework and vendor types upward into the logic.

## Decision

Adopt **hexagonal / ports-and-adapters**. The domain core (`atlas/domain/`)
imports only Protocol ports (`atlas/domain/ports.py`) and pydantic. Concrete
adapters (openai, duckdb, sqlite, fastapi) implement the ports and are injected
in a single composition root (`atlas/composition.py`). The dependency rule is one
directional arrow: domain → ports; adapters → domain.

## Rejected alternatives

- **Layered monolith with repository interfaces only.** Simpler, but interfaces
  usually sit next to implementations and the LLM/vendor types still bleed into
  services. Doesn't give the clean "run the whole platform on a stub" property.
- **Framework-centric (FastAPI services everywhere).** Fast to start, but couples
  the core to HTTP/pydantic-request objects and makes the CLI and eval harness
  awkward second-class citizens. Testing needs a running app.
- **Full onion/DDD with aggregates + domain events now.** Too heavy for a Phase-1
  slice; the ceremony would outweigh the single workload.

## Consequences

- (+) The stub LLM and real OpenAI adapter satisfy the same port, so tests, CI,
  the CLI, and the gateway all exercise identical core logic.
- (+) New retrieval sources / providers are additive — implement a port, register
  in composition. No core change (see the empty diff other repos plug into).
- (−) One extra indirection (ports) and a hand-rolled composition root. Accepted:
  it is the seam that makes everything else honest and testable.
