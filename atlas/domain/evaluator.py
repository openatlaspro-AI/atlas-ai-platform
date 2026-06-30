"""Evaluator: scores a completed Trace on groundedness, retrieval-hit, cost, latency.

Deterministic and offline. Groundedness here means "the answer's claims overlap
the retrieved evidence" — measured by token overlap between the answer and its
citations. This is a heuristic proxy (a Phase-2 seam swaps in an LLM judge),
honest about being a heuristic.
"""

from __future__ import annotations

import re

from atlas.domain.models import Trace, Verdict

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are",
    "with", "by", "at", "from", "that", "this", "it", "as", "be", "has", "have",
    "best", "which", "what", "how", "do", "does", "their", "they", "we", "you",
}


def _tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 2}


def groundedness(answer: str, evidence: str) -> float:
    """Fraction of answer content-tokens supported by the evidence."""
    a = _tokens(answer)
    if not a:
        return 0.0
    e = _tokens(evidence)
    supported = len(a & e)
    return round(supported / len(a), 4)


class GroundednessEvaluator:
    """Implements the Evaluator port."""

    def __init__(self, threshold: float = 0.35):
        self.threshold = threshold

    def evaluate(self, trace: Trace) -> Verdict:
        evidence = " ".join(c.snippet for c in trace.citations)
        score = groundedness(trace.answer, evidence)
        retrieval_hit = len(trace.citations) > 0
        grounded = retrieval_hit and score >= self.threshold
        notes = []
        if not retrieval_hit:
            notes.append("no citations retrieved")
        if retrieval_hit and not grounded:
            notes.append(f"groundedness {score} < threshold {self.threshold}")
        return Verdict(
            grounded=grounded,
            groundedness_score=score,
            retrieval_hit=retrieval_hit,
            cost_usd=trace.cost.usd,
            latency_ms=trace.latency_ms,
            notes=notes,
        )
