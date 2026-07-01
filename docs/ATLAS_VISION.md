# Atlas Vision — the full enterprise spec, sequenced

Atlas Phase 1 (this repo) is a real, tested hexagonal core with **one** vertical
slice. The full vision is an enterprise AI operating system. **Nothing from that
vision is dropped — it is sequenced.** Every item below names the phase it lands
in, a one-line rationale for deferring it past Phase 1, and the **seam** (an
existing port/module) it plugs into so the deferral is credible, not hand-wavy.

Legend for "seam": the concrete extension point already present in Phase 1.

## Phase 1 — shipped (for reference)

Hexagonal core; ports (`LLM`, `Retriever`, `Tool`, `MemoryStore`, `Guardrail`,
`Evaluator`, `Tracer`); policy model router + fallback; guardrails
(injection/PII/SQL/output); span-tree observability + cost; grounding-critic
orchestrator; dense/BM25/hybrid-RRF + guarded-SQL retrieval; MCP-style guarded
SQL tool; in-memory + SQLite memory; FastAPI gateway (auth/rate-limit/RBAC/
metrics); CLI; freight-ops workload; labeled eval with real receipts; Docker + CI.

---

## Phase 2 — depth on the core (make the one slice excellent, add the obvious seams)

| Item | Why deferred past P1 | Seam it plugs into |
| --- | --- | --- |
| **LLM-judge evaluator** (faithfulness/answer-correctness) | P1 uses a deterministic overlap heuristic to keep CI offline; a judge needs a model call | `Evaluator` port — swap `GroundednessEvaluator` for an LLM-judge adapter |
| **Multi-agent LangGraph topology** (planner / retriever / analyst / critic as nodes, branching + parallel) | P1's flow is linear with one retry; graphs pay off with real branching | `Orchestrator` seam (ADR-0003); LangGraph already a dependency |
| **Cross-encoder reranker** | RRF is a strong default; reranking adds a model call/latency | `Retriever` port — a `RerankingRetriever` wrapping hybrid |
| **Streaming responses (SSE)** | P1 returns whole answers to keep the trace atomic | gateway driving adapter; orchestrator yields span events |
| **Semantic long-term memory** (pgvector/embeddings recall) | P1 ships conversation memory only | `MemoryStore` port — add a `SemanticMemoryStore` adapter |
| **Full MCP server pool** (multiple external MCP tools, incl. databricks-mcp) | P1 ships one guarded SQL tool to prove the pattern | `Tool` + `ToolRegistry` — register more MCP-backed tools |
| **Additional retrieval sources** (web, API, graph) | P1 scopes to docs + warehouse | `Retriever` port — new adapters, unchanged core |
| **OTLP trace export → Tempo/Grafana, Prometheus scrape** | P1 keeps observability in-process (no collector required) | `Tracer` port + `/metrics` — add an OTLP exporter adapter |
| **Prompt/version registry + prompt evals** | P1 inlines the synth/system prompt | new adapter behind the orchestrator's prompt-building seam |
| **Cost budget enforcement per task/tenant** | P1 accounts cost but doesn't cap it | router + orchestrator; `Cost` model already threaded through |

## Phase 3 — scale, distribute, and multi-tenant

| Item | Why deferred past P1 | Seam it plugs into |
| --- | --- | --- |
| **Microservice split** (router/retrieval/eval/gateway) | P1 is a modular monolith by design (ADR-0002) | every port becomes a network boundary; models are the wire contract |
| **Kafka** event backbone (async task ingestion, audit stream) | P1 is synchronous request/response | gateway driving adapter → producer; a consumer driving adapter |
| **Ray** for distributed/parallel agent + batch eval execution | P1 runs in one process | orchestrator execution strategy; workload fan-out |
| **Celery** async task queue (long-running workflows, retries, scheduling) | P1 executes tasks inline in the request | gateway → task queue; a worker driving adapter consumes the same orchestrator |
| **MLflow** experiment/prompt/model registry + A/B and eval tracking | P1 versions prompts in code and writes eval receipts to JSON | `Evaluator` + a prompt-registry port → MLflow tracking adapter |
| **Qdrant** vector store | P1 uses in-process embeddings over a small corpus | `Retriever` (`DenseRetriever`) — swap the vector backend |
| **Neo4j** knowledge graph retrieval | not needed for the P1 corpus | `Retriever` port — a `GraphRetriever` adapter |
| **Multi-tenancy** (tenant isolation, per-tenant keys/config/data) | P1 is single-tenant with one API key | gateway auth (`_role_for_key` → tenant registry) + config + data-path scoping |
| **RBAC/ABAC expansion, SSO/OIDC** | P1 has role→route RBAC with a static key | gateway `authorize` dependency |
| **Cost optimizer** (learned/cost-aware routing, caching, batching) | P1's router uses coarse heuristics (ADR-0004) | `ModelRouter` policy object |
| **k8s / Helm / Terraform** deployment | P1 ships Docker + compose | infra/ — add manifests/charts/modules |
| **Autoscaling + rate-limit backing store (Redis)** | P1 uses an in-process token bucket | `RateLimiter` — swap the bucket store |

## Phase 4 — the broader product surface (more workloads & the UI)

| Item | Why deferred past P1 | Seam it plugs into |
| --- | --- | --- |
| **Web UI dashboard** (chat, trace explorer, eval dashboards) | P1 exposes API + CLI; UI is a separate front-end concern | consumes the gateway API (`/v1/tasks`, `/v1/traces/{id}`, `/metrics`) |
| **Autonomous-SWE workload** (code-writing/PR agent) | a distinct workload; P1 proves the pattern with freight-ops | new module under `atlas/workloads/`, same orchestrator/ports |
| **Quant-research workload** (signal/backtest analyst agent) | distinct domain; reuses retrieval + SQL guard | new `workloads/` module + domain-specific tools |
| **Enterprise connectors** (Slack, Jira, Salesforce, Google Workspace, Databricks) | integration breadth; P1 scopes to a self-contained slice | `Tool`/`Retriever` adapters + gateway ingress |
| **Human-in-the-loop approval & audit workflows** | governance layer atop stable execution | orchestrator step + gateway; `Trace` is the audit record |
| **Fine-tuned / local models** (vLLM, on-prem) | P1 targets stub + OpenAI | `LLM` port — a local-model adapter |
| **Data governance / lineage, PII vault** | builds on P1 guardrails | `Guardrail` port + a lineage adapter over the span tree |

---

## Deferral principle

Every deferred item lands behind a port or module that **already exists** in
Phase 1. That is the point of building the hexagon first: breadth is added as
adapters and workloads, not as rewrites. If an item below cannot name its seam, it
is not yet designed — and Phase 1 deliberately did not pretend otherwise.
