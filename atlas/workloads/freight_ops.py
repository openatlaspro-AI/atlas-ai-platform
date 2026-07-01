"""Freight-ops analyst workload — the vertical slice.

Implements the orchestrator's `Workload` protocol: classify a query into a
retrieval route (docs / data / both), then gather evidence from hybrid doc
retrieval and/or the guarded SQL warehouse. Pure composition over the retriever
ports — no LLM/framework imports here.
"""

from __future__ import annotations

import re

from atlas.domain.models import Citation, Route
from atlas.domain.ports import Retriever

# Strong numeric signals: an aggregate/ranking question that only the warehouse
# can answer. These are the phrases that genuinely need SQL.
_DATA_TERMS = re.compile(
    r"\b(on[- ]?time rate|cheapest|fastest|average|avg|how many|count|best on|"
    r"worst|most shipments?|cost per|per shipment|by carrier|which carrier)\b",
    re.IGNORECASE,
)
# Policy / definition / rule signals: answerable only from the doc corpus.
_DOCS_TERMS = re.compile(
    r"\b(policy|policies|rule|rules|definition|defined?|require[ds]?|requirement|"
    r"allowed|documentation|documents?|detention|demurrage|claim|claims|compliance|"
    r"scorecard|surcharge|hazmat|accessorial|procedure|standard|standards|"
    r"threshold|rating|methodology|how is|how are|how long)\b",
    re.IGNORECASE,
)


class FreightOpsWorkload:
    def __init__(self, doc_retriever: Retriever, sql_retriever: Retriever):
        self._docs = doc_retriever
        self._sql = sql_retriever

    def classify(self, query: str) -> Route:
        wants_data = bool(_DATA_TERMS.search(query))
        wants_docs = bool(_DOCS_TERMS.search(query))
        if wants_data and wants_docs:
            return Route.BOTH
        if wants_docs and not wants_data:
            return Route.DOCS
        if wants_data and not wants_docs:
            return Route.DATA
        # Default: documents are the safer grounding source.
        return Route.DOCS

    def gather(self, query: str, route: Route, *, k: int) -> list[Citation]:
        citations: list[Citation] = []
        if route in (Route.DATA, Route.BOTH):
            try:
                citations.extend(self._sql.retrieve(query, k=k))
            except Exception:  # noqa: BLE001 — a bad SQL path must not crash the slice
                pass
        if route in (Route.DOCS, Route.BOTH):
            citations.extend(self._docs.retrieve(query, k=k))
        return citations
