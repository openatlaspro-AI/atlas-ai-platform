"""Hybrid retriever: Reciprocal Rank Fusion (RRF) of dense + BM25.

RRF is rank-based, so it fuses two retrievers with incomparable score scales
without tuning. score(d) = sum_r 1 / (rrf_k + rank_r(d)).
"""

from __future__ import annotations

from atlas.domain.models import Citation
from atlas.domain.ports import Retriever


def rrf_fuse(
    dense: list[Citation], lexical: list[Citation], *, k: int, rrf_k: int = 60
) -> list[Citation]:
    fused: dict[str, float] = {}
    meta: dict[str, Citation] = {}
    for ranking in (dense, lexical):
        for rank, cit in enumerate(ranking):
            fused[cit.source_id] = fused.get(cit.source_id, 0.0) + 1.0 / (rrf_k + rank)
            meta.setdefault(cit.source_id, cit)
    ordered = sorted(fused.items(), key=lambda x: x[1], reverse=True)
    out = []
    for source_id, score in ordered[:k]:
        base = meta[source_id]
        out.append(
            Citation(
                source_id=base.source_id,
                source_type=base.source_type,
                snippet=base.snippet,
                score=round(score, 6),
            )
        )
    return out


class HybridRetriever:
    """Implements the Retriever port via RRF over two retrievers."""

    def __init__(self, dense: Retriever, lexical: Retriever, rrf_k: int = 60):
        self._dense = dense
        self._lexical = lexical
        self._rrf_k = rrf_k

    def retrieve(self, query: str, *, k: int = 4) -> list[Citation]:
        # Pull a wider candidate set from each before fusing.
        pool = max(k * 2, 8)
        dense = self._dense.retrieve(query, k=pool)
        lexical = self._lexical.retrieve(query, k=pool)
        return rrf_fuse(dense, lexical, k=k, rrf_k=self._rrf_k)
