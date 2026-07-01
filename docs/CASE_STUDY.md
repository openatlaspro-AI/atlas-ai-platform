# Case Study — Atlas AI Platform (Phase 1)

## The problem

Enterprise "AI platform" projects tend to fail in one of two ways: they ship a
broad skeleton where most components are stubs that never ran, or they ship one
clever demo with no architecture underneath. The brief here was the opposite of
both: build a **real, tested, hexagonal core** with **one** workload running
end-to-end, and capture the entire remaining enterprise vision as an honest,
seam-mapped roadmap — no faked components, no fabricated metrics.

## The decision that shaped everything: honesty as an architectural constraint

The rule "a component is implemented-and-tested or it's roadmap" is not a
documentation style — it drove the design. It forced:

1. **A stub LLM adapter as a first-class citizen** (ADR-0008), so the whole
   platform runs offline and deterministically. Without it, "tested" would mean
   "mocked", and the integration test wouldn't exercise real orchestration.
2. **Ports before breadth** (ADR-0001). Every future capability had to name the
   seam it plugs into (see `ATLAS_VISION.md`). If it couldn't, it wasn't designed
   — and we said so rather than stubbing it.
3. **Real eval receipts** committed from an actual OpenAI run, with the provider
   labeled so stub numbers can never masquerade as quality.

## Architecture in one paragraph

A pure domain core (orchestrator, model router, guardrails, evaluator,
observability) depends only on Protocol ports. Adapters (stub/OpenAI LLM;
dense/BM25/hybrid/SQL retrieval; guarded SQL tool; memory) implement those ports
and are injected in one composition root. Two driving adapters — a FastAPI
gateway and a CLI — sit over the same core. One workload, freight-ops, wires the
slice: guard → route → hybrid-retrieve and/or guarded-SQL → synthesize → critic
(retry ≤ 2) → guard → evaluate, emitting a full span-tree Trace with cost.

## Tradeoffs I made deliberately (and the ADRs that record them)

- **Hand-rolled orchestration, not LangGraph yet** (ADR-0003) — the linear slice
  didn't justify a graph engine; LangGraph is the documented Phase-2 substrate.
- **Modular monolith, not microservices** (ADR-0002) — fastest honest path to a
  runnable slice; every port is the future network boundary.
- **RRF hybrid retrieval, not weighted fusion or a reranker** (ADR-0005) —
  tuning-free and strong; reranker is roadmapped behind the `Retriever` port.
- **sqlglot AST guard, not a regex blocklist** (ADR-0006) — structure-aware
  safety for untrusted LLM SQL, unit-tested with attack inputs.
- **Grounding-critic with bounded retry + honest low-confidence** (ADR-0007) —
  never serve a hallucination silently.

## What the real eval taught me (and what I fixed honestly)

Running the eval against OpenAI surfaced three genuine defects that the stub had
hidden. I fixed them rather than papering over the numbers:

1. **Bogus latency on blocked tasks** — an early `return` inside the root span's
   `with` block left the span unclosed, yielding a nonsensical negative duration.
   Restructured so the root span always closes before finalize.
2. **Route misclassification** — the freight classifier dragged policy/definition
   questions ("how is on-time *defined*?") into the SQL-only path because they
   mention "on-time"/"carrier". With no policy evidence, the model correctly
   answered "the evidence doesn't define this" → ungrounded. Tightened the
   classifier; routing accuracy went 73% → 93%.
3. **PII false positive** — the credit-card regex redacted a 16-digit float tail
   (`on_time_rate=0.833333…`) as a card number. Anchored the pattern to reject
   decimals; added a regression test.

The final committed receipts (real OpenAI): **routing 93.3%, retrieval 100%,
groundedness 80%, guardrail-catch 100%, ~$0.000085/task**. The 20% ungrounded and
the 60% strict-keyword score are reported as-is — they reflect a conservative
overlap heuristic and a literal-token check, both documented as Phase-2 upgrade
seams, not hidden.

## Scalability & security posture

- **Scale:** the monolith's ports are the seams for a Phase-3 service split
  (Kafka/Ray/Qdrant/Neo4j, k8s) — no domain rewrite, only new adapters.
- **Security:** gateway API-key auth + per-key token-bucket rate limit + RBAC;
  prompt-injection heuristics block before any model call; PII redaction on input
  and output; and — the load-bearing one — every LLM/tool SQL statement passes an
  AST guard (SELECT-only, auto-LIMIT, no filesystem loaders) before touching a
  read-only DuckDB connection.

## What I'd do next

Straight down `ATLAS_VISION.md` Phase 2: swap the heuristic evaluator for an
LLM judge, promote the linear orchestrator to a LangGraph multi-agent topology,
add a reranker and semantic memory — each behind a port that already exists.
