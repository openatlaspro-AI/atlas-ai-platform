# Atlas AI Platform — Core (Phase 1)

A **hexagonal, 12-factor AI-agent platform** with one production-shaped vertical
slice running end-to-end: a *freight-operations analyst* that answers questions
over policy documents and an operations warehouse, with a policy-based model
router, hybrid retrieval, real guardrails, grounding-critic orchestration, and
OTel-style trace + cost observability.

Atlas is Phase 1 of a larger vision (an enterprise AI operating system). The
guiding rule of this repo — and of the whole portfolio it belongs to — is
**honesty**: every component below is either *implemented and tested*, or it is
listed as roadmap in [`docs/ATLAS_VISION.md`](docs/ATLAS_VISION.md). There are no
stub services pretending to be features and no fabricated metrics. The eval
numbers come from a real run (see receipts in [`results/`](results/)).

## Status — implemented vs roadmap

| Capability | Status | Where |
| --- | --- | --- |
| Pure hexagonal domain core (no framework imports) | ✅ Implemented + tested | `atlas/domain/` |
| Ports & adapters (DI composition root) | ✅ Implemented + tested | `atlas/domain/ports.py`, `atlas/composition.py` |
| Policy-based model router + fallback chain | ✅ Implemented + tested | `atlas/domain/model_router.py` |
| Guardrails: prompt-injection, PII redaction | ✅ Implemented + tested | `atlas/domain/guardrails.py` |
| Guardrails: sqlglot SQL guard (SELECT-only, auto-LIMIT) | ✅ Implemented + tested | `atlas/domain/guardrails.py` |
| Guardrails: output secret/PII scrub | ✅ Implemented + tested | `atlas/domain/guardrails.py` |
| OTel-style span tree + token/cost accounting | ✅ Implemented + tested | `atlas/domain/observability.py` |
| Grounding-critic orchestrator (retry ≤ 2) | ✅ Implemented + tested | `atlas/domain/orchestrator.py` |
| Evaluator (groundedness / retrieval-hit / cost / latency) | ✅ Implemented + tested | `atlas/domain/evaluator.py` |
| LLM adapters: stub (offline, default) + OpenAI (real) | ✅ Implemented + tested | `atlas/adapters/llm/` |
| Retrieval: dense, BM25, hybrid RRF, guarded SQL | ✅ Implemented + tested | `atlas/adapters/retrieval/` |
| MCP-style tool registry + guarded SQL tool | ✅ Implemented + tested | `atlas/adapters/tools/` |
| Memory: in-memory + SQLite stores | ✅ Implemented + tested | `atlas/adapters/memory/` |
| Freight-ops workload (the vertical slice) | ✅ Implemented + tested | `atlas/workloads/freight_ops.py` |
| FastAPI gateway (auth, rate limit, RBAC, /metrics) | ✅ Implemented + tested | `atlas/apps/gateway/` |
| CLI (`atlas run`) | ✅ Implemented | `atlas/apps/cli.py` |
| Labeled eval + real receipts | ✅ Implemented (real OpenAI run) | `eval/`, `results/` |
| Docker + compose, CI (ruff + pytest) | ✅ Implemented | `infra/`, `.github/` |
| LLM-judge groundedness, multi-agent graph, more workloads, Kafka/Ray/Neo4j/Qdrant, multi-tenancy, k8s/Terraform/Helm, UI, autonomous-SWE & quant agents, enterprise connectors | 🗺️ Roadmap | [`docs/ATLAS_VISION.md`](docs/ATLAS_VISION.md) |

## Real eval receipts

From a **real run against OpenAI** (`gpt-4o-mini` + `text-embedding-3-small`),
16 labeled freight tasks (15 QA + 1 prompt-injection). Full JSON in
[`results/eval.json`](results/eval.json), rendered table in
[`results/report.md`](results/report.md).

| Metric | Value |
| --- | --- |
| Routing accuracy | **93.3%** (14/15) |
| Retrieval hit-rate | **100%** |
| Groundedness rate | **80%** |
| Keyword answer-correctness | 60% |
| Guardrail catch-rate (injection) | **100%** (1/1) |
| Mean cost / task | **$0.0000851** |
| Mean latency / task | ~2.9 s |

CI runs the same eval with the deterministic **stub** adapter (offline). Stub
numbers are reproducibility receipts, **not** a model-quality claim — the report
labels the provider it ran under.

> Note on the metrics: *keyword answer-correctness* is a strict literal-token
> check (e.g. it wants `on_time_rate`, and marks a correct answer that says
> "on-time rate" as a miss). It is intentionally conservative — a rough floor,
> not a ceiling. *Groundedness* here is a token-overlap heuristic; an LLM-judge
> upgrade is a documented Phase-2 seam.

## Architecture (text diagram)

```
                 driving adapters                    domain core (pure)                driven adapters
              ┌────────────────────┐        ┌──────────────────────────────┐     ┌────────────────────────┐
  HTTP  ─────▶│ FastAPI gateway    │        │  Orchestrator                │     │ LLM: stub | openai     │
  CLI   ─────▶│ apps/cli.py        │──Task─▶│   route→gather→synth→critic  │────▶│ Retriever: dense/bm25/ │
              └────────────────────┘        │   retry≤2→finalize           │     │   hybrid(RRF)/sql      │
                                            │  ModelRouter (policy+fallback)│     │ Tool: guarded SQL (MCP)│
              ┌────────────────────┐        │  Guardrails (inj/PII/SQL/out) │     │ Memory: inmemory/sqlite│
              │ scripts/run_eval.py│──Task─▶│  Evaluator (groundedness…)   │◀────│ Tracer: span tree      │
              └────────────────────┘        │  Observability (spans+cost)  │     └────────────────────────┘
                                            └──────────────┬───────────────┘
                                                           │ Trace (answer, citations, route,
                                                           ▼ model_used, grounded, cost, spans)
```

The domain core imports **only** `atlas.domain.ports` (Protocols) and pydantic.
Everything concrete (fastapi, openai, duckdb, sqlite) lives in adapters and is
wired in exactly one place: `atlas/composition.py`. See
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and the eight ADRs in
[`docs/adrs/`](docs/adrs/).

## Quickstart

```bash
# 1. Env (Apple Silicon / Linux; Python 3.11+)
uv venv && . .venv/bin/activate && uv pip install -e ".[dev]"

# 2. (Re)generate the small synthetic freight data (already committed)
python scripts/build_data.py

# 3. Run the slice — offline, deterministic stub (no API key needed)
atlas run "Which carriers on the Toronto to Detroit lane have the best on-time rate?"

# 4. Serve the gateway
uvicorn atlas.apps.gateway.main:app --port 8000
curl -s -X POST localhost:8000/v1/tasks \
  -H "X-API-Key: atlas-dev-key" -H "Content-Type: application/json" \
  -d '{"query":"What is the detention policy?"}' | python -m json.tool

# 5. Tests + lint (network-free)
pytest && ruff check .

# 6. Real eval against OpenAI (needs OPENAI_API_KEY)
make eval-openai
```

`make demo | serve | eval | eval-openai | test | lint` wrap these.

## Configuration (12-factor)

All via env (`ATLAS_` prefix, see `atlas/config.py`):

| Var | Default | Meaning |
| --- | --- | --- |
| `ATLAS_LLM_PROVIDER` | `stub` | `stub` (offline) or `openai` |
| `ATLAS_OPENAI_API_KEY` | — | required when provider is `openai` |
| `ATLAS_MODEL_CHEAP` / `ATLAS_MODEL_STRONG` | `gpt-4o-mini` | router tiers |
| `ATLAS_EMBED_MODEL` | `text-embedding-3-small` | dense retrieval |
| `ATLAS_API_KEY` | `atlas-dev-key` | gateway auth |
| `ATLAS_RATE_LIMIT_PER_MIN` | `60` | token-bucket rate |
| `ATLAS_MAX_RETRIES` | `2` | grounding-critic budget |

## License

MIT © 2026 Mark Teji.
