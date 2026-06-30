"""Pure domain models for Atlas.

No framework imports (no fastapi/openai). These are the vocabulary the whole
platform speaks: a Task flows in, a Trace flows out.
"""

from __future__ import annotations

import time
import uuid
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class Route(str, Enum):
    """Which retrieval path(s) the orchestrator chose for a task."""

    DOCS = "docs"
    DATA = "data"
    BOTH = "both"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Citation(BaseModel):
    """A grounded reference returned alongside an answer."""

    source_id: str
    source_type: str  # "doc" | "sql"
    snippet: str
    score: float = 0.0


class Cost(BaseModel):
    """Token + dollar accounting for a unit of work."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    usd: float = 0.0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def __add__(self, other: Cost) -> Cost:
        return Cost(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            usd=round(self.usd + other.usd, 8),
        )


class Span(BaseModel):
    """One node in the OTel-style trace tree."""

    span_id: str = Field(default_factory=lambda: _new_id("span"))
    parent_id: str | None = None
    name: str = ""
    start_ms: float = 0.0
    end_ms: float = 0.0
    attributes: dict[str, Any] = Field(default_factory=dict)
    cost: Cost = Field(default_factory=Cost)
    error: str | None = None

    @property
    def duration_ms(self) -> float:
        return round(self.end_ms - self.start_ms, 3)


class AgentStep(BaseModel):
    """A logical step the orchestrator took (router/retrieval/synth/critic)."""

    name: str
    detail: str = ""
    attributes: dict[str, Any] = Field(default_factory=dict)


class Verdict(BaseModel):
    """The evaluator's judgment of a completed task."""

    grounded: bool = False
    groundedness_score: float = 0.0
    retrieval_hit: bool = False
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    notes: list[str] = Field(default_factory=list)


class GuardrailFinding(BaseModel):
    """Result of a guardrail check."""

    blocked: bool = False
    risk: RiskLevel = RiskLevel.LOW
    reasons: list[str] = Field(default_factory=list)
    redactions: int = 0


class Task(BaseModel):
    """A unit of work flowing into the platform."""

    task_id: str = Field(default_factory=lambda: _new_id("task"))
    query: str
    role: str = "analyst"
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_ms: float = Field(default_factory=lambda: time.time() * 1000.0)


class Trace(BaseModel):
    """The complete record of how a Task was handled. The product's receipt."""

    trace_id: str = Field(default_factory=lambda: _new_id("trace"))
    task_id: str = ""
    query: str = ""
    answer: str = ""
    route: Route | None = None
    model_used: str = ""
    model_reason: str = ""
    grounded: bool = False
    citations: list[Citation] = Field(default_factory=list)
    steps: list[AgentStep] = Field(default_factory=list)
    spans: list[Span] = Field(default_factory=list)
    verdict: Verdict | None = None
    input_guardrail: GuardrailFinding | None = None
    output_guardrail: GuardrailFinding | None = None
    retries: int = 0
    cost: Cost = Field(default_factory=Cost)
    latency_ms: float = 0.0
    error: str | None = None
