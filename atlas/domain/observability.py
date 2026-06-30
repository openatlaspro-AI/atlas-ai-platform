"""In-process OTel-style span tree + token/cost accounting.

No external collector. A `SpanTree` hands out context-manager spans; each span
records duration, attributes, and cost. Costs roll up to the root. Exportable
as plain Span models for embedding in a Trace or serializing to JSON.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

from atlas.domain.models import Cost, Span


class _ActiveSpan:
    """Mutable handle returned inside a `with tree.span(...)` block."""

    def __init__(self, span: Span):
        self._span = span

    @property
    def span_id(self) -> str:
        return self._span.span_id

    def set(self, key: str, value) -> None:
        self._span.attributes[key] = value

    def add_cost(self, cost: Cost) -> None:
        self._span.cost = self._span.cost + cost

    def set_error(self, message: str) -> None:
        self._span.error = message


class SpanTree:
    """Records a tree of spans for one task. Implements the Tracer port."""

    def __init__(self) -> None:
        self._spans: list[Span] = []

    @contextmanager
    def span(self, name: str, parent_id: str | None = None) -> Iterator[_ActiveSpan]:
        span = Span(name=name, parent_id=parent_id, start_ms=time.perf_counter() * 1000.0)
        active = _ActiveSpan(span)
        self._spans.append(span)
        try:
            yield active
        except Exception as exc:  # record then re-raise; observability must not swallow
            span.error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            span.end_ms = time.perf_counter() * 1000.0

    def export(self) -> list[Span]:
        return list(self._spans)

    def total_cost(self) -> Cost:
        total = Cost()
        for s in self._spans:
            total = total + s.cost
        return total

    def total_duration_ms(self) -> float:
        """Wall-clock of the root (first) span if present, else sum of top-level."""
        if not self._spans:
            return 0.0
        root = self._spans[0]
        return root.duration_ms
