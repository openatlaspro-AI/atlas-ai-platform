"""Ports — the Protocol seams of the hexagon.

The domain core depends ONLY on these. Adapters (openai, duckdb, sqlite, ...)
implement them. Swap an adapter without touching domain logic.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from atlas.domain.models import (
    Cost,
    GuardrailFinding,
    Span,
    Task,
    Trace,
    Verdict,
)


class LLMResult:
    """Plain result holder (not pydantic to keep ports import-light)."""

    def __init__(self, text: str, cost: Cost, model: str):
        self.text = text
        self.cost = cost
        self.model = model


@runtime_checkable
class LLM(Protocol):
    """A chat-completion + embedding provider."""

    name: str

    def complete(self, prompt: str, *, model: str, system: str | None = ...) -> LLMResult:
        ...

    def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        ...


@runtime_checkable
class Retriever(Protocol):
    """Returns scored citations for a query."""

    def retrieve(self, query: str, *, k: int = ...) -> list:
        ...


@runtime_checkable
class Tool(Protocol):
    """An MCP-style callable tool."""

    name: str
    description: str

    def run(self, **kwargs) -> dict:
        ...


@runtime_checkable
class MemoryStore(Protocol):
    """Conversation / semantic memory."""

    def append(self, session_id: str, role: str, content: str) -> None:
        ...

    def history(self, session_id: str) -> list[dict]:
        ...


@runtime_checkable
class Guardrail(Protocol):
    """Input/output/tool safety checks."""

    def check_input(self, text: str) -> tuple[str, GuardrailFinding]:
        ...

    def check_output(self, text: str) -> tuple[str, GuardrailFinding]:
        ...


@runtime_checkable
class Evaluator(Protocol):
    """Scores a completed task."""

    def evaluate(self, trace: Trace) -> Verdict:
        ...


@runtime_checkable
class Tracer(Protocol):
    """OTel-style span emitter."""

    def span(self, name: str, parent_id: str | None = ...):
        ...

    def export(self) -> list[Span]:
        ...
