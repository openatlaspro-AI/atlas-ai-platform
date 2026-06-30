"""BM25 lexical retriever over the policy-doc corpus."""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from atlas.adapters.retrieval.dense import load_corpus
from atlas.domain.models import Citation

_WORD = re.compile(r"[a-z0-9]+")


def _tok(text: str) -> list[str]:
    return _WORD.findall(text.lower())


class BM25Retriever:
    """Implements the Retriever port using BM25 lexical scoring."""

    def __init__(self, docs_path: str):
        self._docs = load_corpus(docs_path)
        self._bm25 = BM25Okapi([_tok(body) for _, body in self._docs])

    def retrieve(self, query: str, *, k: int = 4) -> list[Citation]:
        scores = self._bm25.get_scores(_tok(query))
        ranked = sorted(
            zip(scores, self._docs, strict=True), key=lambda x: x[0], reverse=True
        )
        out = []
        for score, (doc_id, body) in ranked[:k]:
            out.append(
                Citation(
                    source_id=doc_id,
                    source_type="doc",
                    snippet=body.strip().replace("\n", " ")[:300],
                    score=round(float(score), 4),
                )
            )
        return out
