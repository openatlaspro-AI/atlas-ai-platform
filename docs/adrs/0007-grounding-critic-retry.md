# ADR-0007: Grounding-critic retry loop vs single-pass synthesis

**Status:** Accepted · **Date:** 2026-06-30

## Context

A synthesizer can hallucinate beyond the retrieved evidence. We want answers that
are grounded in citations, and we want ungrounded answers flagged honestly rather
than served with false confidence.

## Decision

After synthesis, a **critic** (the `Evaluator`) scores groundedness of that
answer against the retrieved evidence. If ungrounded and the retry budget
(`max_retries=2`) allows, synthesis re-runs. If the budget is exhausted while
still ungrounded, the answer is returned with an explicit
`[low-confidence: not fully grounded]` marker. Each attempt is its own span.

## Rejected alternatives

- **Single-pass, no critic.** Cheapest, but ships hallucinations silently — the
  opposite of the honesty goal.
- **Unbounded retry until grounded.** Unbounded cost/latency and can loop forever
  when evidence genuinely lacks the answer. A small bounded budget + honest
  low-confidence is the right trade.
- **Separate LLM-judge critic now.** More faithful than token-overlap, but adds a
  model call and non-determinism to CI. Deferred: the `Evaluator` port is exactly
  the seam to drop in an LLM judge (Phase 2, ATLAS_VISION).

## Consequences

- (+) Grounded answers where evidence supports them; a visible low-confidence
  signal where it doesn't (observed in the real run: 80% grounded, the rest
  correctly marked low-confidence rather than faked).
- (+) Bounded, predictable cost — the retry count is on the trace.
- (−) The Phase-1 groundedness signal is a heuristic (token overlap), so the
  critic can be fooled by paraphrase. Documented; LLM-judge upgrade is planned.
