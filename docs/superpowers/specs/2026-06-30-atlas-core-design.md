# Atlas AI Platform — Core (Phase 1) Design & Plan

**Date:** 2026-06-30
**Repo:** new — `openatlaspro-AI/atlas-ai-platform` (branch `build/atlas-core`)
**Status:** Approved (autonomous). Phase 1 of a documented multi-phase vision.

## Framing (architect's note — READ)

The full Atlas vision is an enterprise AI operating system (~8–10 products). **Phase 1 builds a REAL,
runnable, tested hexagonal core with ONE end-to-end vertical slice**, and captures the entire
remaining vision as an ADR-backed roadmap (`ATLAS_VISION.md`). The credibility rule from every other
repo in this portfolio applies: **no stub services pretending to be features, no fabricated metrics.**
A component is either implemented + tested, or it is explicitly listed as roadmap. That honesty IS
the principal-level signal.

Atlas does NOT re-implement the existing portfolio repos — it defines clean **ports** and treats them
as pluggable **adapters/workloads** (freight-rag-agents, databricks-mcp, production-rag-eval).

## Architecture

Hexagonal / clean architecture, 12-factor, dependency-injected. Pure domain core (no framework
imports) behind ports; adapters implement ports; a FastAPI gateway is one driving adapter.

```
atlas/
  domain/                      # PURE core — no fastapi/openai imports
    models.py                  # Task, AgentStep, Trace, Citation, Verdict, Cost (pydantic)
    ports.py                   # Protocols: LLM, Retriever, Tool, MemoryStore, Guardrail, Evaluator, Tracer
    orchestrator.py            # plan→route→execute workload→critic→finalize; retry loop; emits Trace
    model_router.py            # policy-based model/provider selection (complexity/cost/latency) + fallback chain
    guardrails.py              # input: prompt-injection heuristics + PII redaction; tool: sqlglot SQL guard; output: filter
    evaluator.py               # groundedness + retrieval-hit + cost/latency scoring of a completed Task
    observability.py           # span tree (OTel-style), token+cost accounting, JSON trace export
  adapters/
    llm/openai_llm.py          # OpenAI chat+embeddings adapter (real)
    llm/stub_llm.py            # deterministic offline adapter (tests/CI/demo without a key)
    retrieval/{dense,bm25,hybrid,sql}.py   # dense (embeddings), BM25, RRF hybrid, guarded DuckDB SQL
    tools/mcp_registry.py      # Tool registry + an MCP-style tool (guarded SQL tool ~ databricks-mcp)
    memory/{inmemory,sqlite}.py# conversation + semantic memory store
  workloads/
    freight_ops.py             # the vertical slice: a freight-ops analyst workload wired through the core
  apps/
    gateway/main.py            # FastAPI: POST /v1/tasks, GET /v1/traces/{id}, /healthz, /metrics; API-key auth; rate limit
    cli.py                     # `atlas run "question"` — runs the slice locally (stub or openai)
  config.py                    # 12-factor settings (env)
eval/eval_set.jsonl            # ~15 labeled tasks for the slice
scripts/run_eval.py            # runs the slice over eval_set -> results/eval.json + report.md (REAL)
tests/                         # unit per port/adapter (mocked LLM) + ONE integration test of the slice (network-free)
infra/Dockerfile, docker-compose.yml
.github/workflows/ci.yml       # ruff + pytest (no network/model)
docs/
  ARCHITECTURE.md              # C4-style (context→container→component, text), the hexagonal seams, data flow
  adrs/0001..0008-*.md         # one ADR per real tradeoff (see below)
  ATLAS_VISION.md              # FULL enterprise spec mapped to phases — everything not in Phase 1 lives here as roadmap
  CASE_STUDY.md                # portfolio case study: decisions, tradeoffs, scalability, security, eval, roadmap
README.md, LICENSE, Makefile, pyproject.toml
```

## The one vertical slice (must work end-to-end, tested)

`POST /v1/tasks {"query": "..."}`:
1. **Guardrails (input)** — prompt-injection check + PII redaction.
2. **Model router** — pick model by task policy (returns chosen model + reason; OpenAI or stub).
3. **Orchestrator** — router classifies (docs/data/both) → freight workload runs **hybrid retrieval**
   (dense+BM25 RRF over policy docs) and/or **guarded SQL** (sqlglot) over a DuckDB ops warehouse →
   **synthesizer** composes a cited answer → **critic** checks groundedness, retry ≤2 then low-confidence.
4. **Guardrails (output)** — filter.
5. **Evaluator** — groundedness + cost/latency.
6. **Observability** — full span tree + token/cost; returned and retrievable via `GET /v1/traces/{id}`.

Response includes: answer, citations, route, model_used, grounded flag, cost_usd, latency_ms, trace_id.

## Model router (ADR-worthy)

Policy object maps task signals → model tier (e.g. cheap model for routing/classification, stronger
for synthesis), with an ordered **fallback chain** on error/timeout. Real OpenAI tier names; the stub
adapter satisfies the same port so the whole platform runs offline deterministically.

## Guardrails / security (real, not stubbed)

- Prompt-injection: heuristic detectors (instruction-override patterns, tool-exfil phrases) → risk score.
- PII: regex redaction (email/phone/cc/ssn-like) on inputs and traces.
- SQL guard: sqlglot AST — SELECT/CTE only, single-statement, auto-LIMIT, block filesystem functions.
- Output filter: secret-pattern / disallowed-content scrub.
- Gateway: API-key auth + simple token-bucket rate limit + RBAC scope check (role→allowed routes).
All have unit tests with attack-style inputs.

## Observability (real)

In-process OTel-style span tree (`observability.py`): every orchestrator/agent/tool/retrieval step is a
span with duration, tokens, cost; exported as JSON. `/metrics` exposes counters (tasks, tokens, cost,
errors) in Prometheus text format. (Hosted Grafana/Tempo/Prometheus = deployment roadmap, documented.)

## Evaluation (real receipts)

`scripts/run_eval.py` runs the slice over `eval/eval_set.jsonl` (~15 labeled freight tasks) and writes
`results/eval.json` + `report.md`: routing accuracy, retrieval hit-rate, groundedness catch-rate,
answer correctness, mean cost/latency. Real numbers only.

## ADRs to write (each = a real tradeoff, with the rejected options)

1. Hexagonal/ports-and-adapters over layered monolith. 2. Single deployable modular monolith for
Phase 1 vs microservices (and the migration seam). 3. LangGraph vs hand-rolled orchestration.
4. Policy-based model router + fallback. 5. Hybrid retrieval (dense+BM25 RRF) + why. 6. sqlglot guard
for LLM SQL. 7. Grounding-critic retry vs single-pass. 8. Stub LLM adapter for deterministic CI.

## ATLAS_VISION.md (capture the WHOLE spec)

Map EVERY item from the enterprise spec (all agents, all retrieval sources, memory types, MCP,
workflow engine, cost optimizer, multi-tenancy, Kafka/Ray/Neo4j/Qdrant, k8s/Terraform/Helm,
UI dashboard, autonomous SWE, quant agent, enterprise connectors) to **Phase 2/3/4** with a one-line
rationale for deferral and the seam it plugs into. Nothing is dropped — it is sequenced.

## Honesty constraints

1. No fabricated metrics — `results/*` from a real `run_eval.py` run (stub adapter is fine for CI;
   the committed eval run uses OpenAI and says so). If OpenAI is unavailable, run with the stub and
   clearly label results as stub-adapter (deterministic, not a quality claim).
2. README has a "Status: implemented vs roadmap" table — brutally honest about what Phase 1 ships.
3. Prefer FEWER components fully working + tested over many half-built. A working slice beats breadth.

## Tests (network-free)

Unit: model_router policy+fallback; guardrails (injection/PII/SQL/output) with attack inputs;
hybrid RRF; evaluator scoring; observability span/cost math; memory store. Integration: the full slice
via stub LLM + real retrieval/guard/eval — asserts a populated Trace, citations, grounded handling,
and a retry case. Never call OpenAI in tests.

## Deliverables (Phase 1)

Public repo, MIT, runnable (`make demo` with stub; `make serve` gateway; `atlas run "..."`), Docker +
compose, CI green, real eval receipts, ARCHITECTURE.md + 8 ADRs + ATLAS_VISION.md + CASE_STUDY.md,
honest status table.

## Resume bullet earned (real numbers post-build)

> Architected **Atlas AI Platform** — a hexagonal, 12-factor AI-agent platform (FastAPI gateway,
> policy-based multi-provider **model router** w/ fallback, **hybrid retrieval**, **guardrails**
> (prompt-injection/PII/sqlglot SQL safety), **grounding-critic** orchestration, and OTel-style
> **trace+cost observability**) with one workload running end-to-end. Labeled eval: routing [X]% /
> groundedness [Y]%; full enterprise roadmap in 8 ADRs. Open source, Dockerized, CI.
