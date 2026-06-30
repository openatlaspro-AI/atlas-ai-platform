"""FastAPI gateway — a driving adapter over the domain core.

Endpoints:
  POST /v1/tasks            run the freight slice, return answer + trace summary
  GET  /v1/traces/{id}      retrieve the full stored trace
  GET  /healthz             liveness
  GET  /metrics             Prometheus text exposition

Security: API-key auth (X-API-Key), per-key token-bucket rate limit, RBAC scope
check (role -> allowed route prefixes). The orchestrator is built once at startup
from Settings (stub or OpenAI).
"""

from __future__ import annotations

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from atlas.apps.gateway.security import RateLimiter, rbac_allows
from atlas.composition import build_orchestrator
from atlas.config import get_settings
from atlas.domain.models import Task, Trace

settings = get_settings()
app = FastAPI(title="Atlas AI Platform", version="0.1.0")

_orchestrator = build_orchestrator(settings)
_rate_limiter = RateLimiter(settings.rate_limit_per_min)
_traces: dict[str, Trace] = {}
_metrics = {"tasks": 0, "errors": 0, "blocked": 0, "tokens": 0, "cost_usd": 0.0}


class TaskRequest(BaseModel):
    query: str
    role: str = "analyst"


class TaskResponse(BaseModel):
    trace_id: str
    answer: str
    route: str | None
    model_used: str
    grounded: bool
    citations: list[dict]
    cost_usd: float
    latency_ms: float
    retries: int


def _role_for_key(api_key: str) -> str:
    # Phase-1 single-key model: the dev key maps to analyst. Multi-tenant key
    # registry is an ATLAS_VISION roadmap item (the seam is here).
    return "analyst" if api_key == settings.api_key else ""


def authorize(request: Request, x_api_key: str | None = Header(default=None)) -> str:
    if x_api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="invalid or missing API key")
    role = _role_for_key(x_api_key)
    if not rbac_allows(settings.role_scopes(role), request.url.path):
        raise HTTPException(status_code=403, detail=f"role '{role}' not allowed on this route")
    if not _rate_limiter.allow(x_api_key):
        raise HTTPException(status_code=429, detail="rate limit exceeded")
    return role


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "provider": settings.llm_provider}


@app.post("/v1/tasks", response_model=TaskResponse)
def create_task(req: TaskRequest, role: str = Depends(authorize)) -> TaskResponse:
    trace = _orchestrator.run(Task(query=req.query, role=req.role))
    _traces[trace.trace_id] = trace
    _metrics["tasks"] += 1
    _metrics["tokens"] += trace.cost.total_tokens
    _metrics["cost_usd"] = round(_metrics["cost_usd"] + trace.cost.usd, 8)
    if trace.error:
        _metrics["errors"] += 1
    if trace.input_guardrail and trace.input_guardrail.blocked:
        _metrics["blocked"] += 1
    return TaskResponse(
        trace_id=trace.trace_id,
        answer=trace.answer,
        route=trace.route.value if trace.route else None,
        model_used=trace.model_used,
        grounded=trace.grounded,
        citations=[c.model_dump() for c in trace.citations],
        cost_usd=trace.cost.usd,
        latency_ms=trace.latency_ms,
        retries=trace.retries,
    )


@app.get("/v1/traces/{trace_id}")
def get_trace(trace_id: str, role: str = Depends(authorize)) -> dict:
    trace = _traces.get(trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="trace not found")
    return trace.model_dump()


@app.get("/metrics", response_class=PlainTextResponse)
def metrics(role: str = Depends(authorize)) -> PlainTextResponse:
    lines = [
        "# HELP atlas_tasks_total Total tasks processed",
        "# TYPE atlas_tasks_total counter",
        f"atlas_tasks_total {_metrics['tasks']}",
        "# HELP atlas_errors_total Total errored tasks",
        "# TYPE atlas_errors_total counter",
        f"atlas_errors_total {_metrics['errors']}",
        "# HELP atlas_blocked_total Tasks blocked by input guardrails",
        "# TYPE atlas_blocked_total counter",
        f"atlas_blocked_total {_metrics['blocked']}",
        "# HELP atlas_tokens_total Total LLM tokens consumed",
        "# TYPE atlas_tokens_total counter",
        f"atlas_tokens_total {_metrics['tokens']}",
        "# HELP atlas_cost_usd_total Total estimated USD cost",
        "# TYPE atlas_cost_usd_total counter",
        f"atlas_cost_usd_total {_metrics['cost_usd']}",
    ]
    return PlainTextResponse("\n".join(lines) + "\n")
