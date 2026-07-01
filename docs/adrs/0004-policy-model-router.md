# ADR-0004: Policy-based model router with a fallback chain

**Status:** Accepted · **Date:** 2026-06-30

## Context

Different steps have different cost/quality needs (cheap classification vs.
stronger synthesis), and providers fail transiently. We want model selection to
be an explicit, testable policy — not scattered `if` statements — and we want a
transient failure to degrade gracefully rather than fail the task.

## Decision

A `ModelPolicy` maps task **signals** (step kind, query complexity) to a model
tier and returns a human-readable **reason**. `ModelRouter.complete_with_fallback`
tries the chosen model, then walks an ordered **fallback chain**, guaranteeing the
cheap model as a final safety net. The chosen model, reason, and the full list of
attempted models are recorded on the span/trace.

## Rejected alternatives

- **Always use one model.** Simple but wastes money on trivial steps and has no
  resilience to a provider blip.
- **Let the LLM pick its own model.** Non-deterministic, unauditable, and a
  security/cost risk.
- **External router service (e.g. a gateway proxy).** Reasonable at scale, but a
  network dependency and opaque to our trace. Deferred; the policy object is the
  seam where such a service could plug in.

## Consequences

- (+) Selection is one pure function → unit-tested for tier choice and for
  fallback-on-failure and total-failure paths.
- (+) The trace shows *why* a model was chosen and whether a fallback fired —
  real observability, not a black box.
- (−) The heuristics (step kind, length threshold) are coarse. Fine, and honest:
  a learned/cost-aware router is a documented Phase-3 item (cost optimizer).
