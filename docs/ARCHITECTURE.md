# Atlas Architecture (Phase 1)

C4-style, text-only. Context → Container → Component, then the hexagonal seams
and the request data flow.

## 1. Context (who/what talks to Atlas)

```
   Analyst / client ──HTTP(JSON)──▶ ┌──────────────────────┐
   Operator (CLI)   ──────────────▶ │  Atlas AI Platform   │──▶ OpenAI API (chat + embeddings) [optional]
   Eval harness     ──────────────▶ │  (Phase 1 core)      │──▶ DuckDB freight warehouse (local file)
                                     └──────────────────────┘──▶ Policy-doc corpus (local markdown)
```

Atlas answers freight-operations questions. Its only hard external dependency is
optional: OpenAI (when `ATLAS_LLM_PROVIDER=openai`). With the default **stub**
provider it is fully self-contained and offline.

## 2. Container (deployable units)

Phase 1 is a **single deployable modular monolith** (see ADR-0002). Logical
containers inside one process:

- **Gateway** (`atlas/apps/gateway`) — FastAPI driving adapter. Auth, rate
  limiting, RBAC, request/response mapping, `/metrics`, trace store.
- **CLI** (`atlas/apps/cli`) — a second driving adapter over the same core.
- **Domain core** (`atlas/domain`) — pure orchestration + policies. No I/O.
- **Adapters** (`atlas/adapters`) — LLM, retrieval, tools, memory. The I/O edge.
- **Workload** (`atlas/workloads/freight_ops`) — composes retrievers into the
  `Workload` the orchestrator drives.
- **Composition root** (`atlas/composition.py`) — the one place adapters are
  chosen and injected.

## 3. Component (inside the domain core)

| Component | Responsibility | Port(s) it depends on |
| --- | --- | --- |
| `Orchestrator` | control flow: guard→route→gather→synth→critic→guard→finalize; retry ≤ 2 | `Workload`, `ModelRouter`, `Guardrails`, `Evaluator` |
| `ModelRouter` | pick a model tier by task signals; fallback chain on failure | `LLM` |
| `Guardrails` | input injection/PII, tool SQL guard, output scrub | — (pure) |
| `Evaluator` | groundedness / retrieval-hit / cost / latency verdict | — (pure) |
| `SpanTree` (observability) | OTel-style spans, token/cost rollup, JSON export | implements `Tracer` |
| `models` | `Task`, `Trace`, `Citation`, `Cost`, `Span`, `Verdict`, … | — |

## 4. Hexagonal seams (ports & adapters)

The core defines **Protocol ports** in `atlas/domain/ports.py`:
`LLM`, `Retriever`, `Tool`, `MemoryStore`, `Guardrail`, `Evaluator`, `Tracer`.

Adapters implement them:

| Port | Adapters (Phase 1) | Roadmap adapters |
| --- | --- | --- |
| `LLM` | `StubLLM` (default), `OpenAILLM` | Anthropic, Azure, local vLLM |
| `Retriever` | `DenseRetriever`, `BM25Retriever`, `HybridRetriever` (RRF), `SQLRetriever` | Qdrant, Neo4j graph, web |
| `Tool` | `GuardedSQLTool` in `ToolRegistry` | full MCP server pool |
| `MemoryStore` | `InMemoryStore`, `SQLiteStore` | Redis, pgvector semantic memory |
| `Tracer` | `SpanTree` | OTLP export → Tempo/Grafana |

Dependency rule: **domain → ports only**. Adapters depend on the domain, never
the reverse. The dependency inversion is realized by hand in `composition.py`
(no DI framework, no magic).

## 5. Request data flow (POST /v1/tasks)

```
1. Gateway authorizes: API key → role → RBAC scope → token-bucket rate limit.
2. Gateway builds a Task and calls Orchestrator.run(task).
3. [span orchestrate]
   a. [span guardrail.input]  injection heuristics + PII redaction.
      └─ if blocked → short-circuit with a safe message (still a full Trace).
   b. [span route.classify]   Workload.classify → Route(docs|data|both).
   c. [span workload.gather]  Route drives HybridRetriever (docs) and/or
      guarded SQLRetriever (data) → Citations.
   d. loop attempt 0..max_retries:
        [span synthesize.N]  ModelRouter.complete_with_fallback(step=synthesis)
                             → answer + Cost; record model + fallback chain.
        [span critic.N]      Evaluator.evaluate(interim) → grounded?
        break if grounded or budget exhausted.
      └─ if never grounded → append a [low-confidence] marker.
   e. [span guardrail.output] secret/PII scrub of the final answer.
4. finalize: export spans, roll up Cost, compute latency, run final Evaluator
   verdict → Trace.
5. Gateway stores the Trace (retrievable at GET /v1/traces/{id}), updates
   Prometheus counters, returns the response summary.
```

Every step is a span with duration + cost; the whole tree ships inside the
`Trace`. Nothing about the flow differs between stub and OpenAI providers — only
the injected `LLM` adapter changes.

## 6. Security model (Phase 1)

- **Gateway:** API-key auth (`X-API-Key`), per-key token-bucket rate limit,
  RBAC (role → allowed route prefixes).
- **Prompt-injection:** heuristic detectors block instruction-override / exfil
  phrasing before any model call.
- **PII:** regex redaction on inputs and on output (email/phone/SSN/CC).
- **SQL safety:** every LLM-proposed or tool-invoked query passes the sqlglot
  AST guard — single read-only SELECT/CTE, auto-LIMIT, filesystem loaders
  blocked — *before* it reaches DuckDB (which is also opened read-only).
- **Output:** secret-pattern scrub (API keys, bearer tokens) on the answer.

## 7. What is deliberately NOT here (see ATLAS_VISION.md)

Multi-agent LangGraph topology, LLM-judge eval, streaming, distributed
transport (Kafka/Ray), graph/vector stores (Neo4j/Qdrant), multi-tenancy,
k8s/Terraform/Helm, a UI, and the other workloads (autonomous-SWE, quant,
enterprise connectors). Each is mapped to a phase with the seam it plugs into.
