"""Dense (embedding) retriever over the policy-doc corpus.

Embeds the corpus once via the injected LLM port, then ranks by cosine
similarity. Works with the stub LLM's deterministic hashed embeddings (offline)
or OpenAI's text-embedding-3-small (real).
"""

from __future__ import annotations

from pathlib import Path

from atlas.domain.models import Citation
from atlas.domain.ports import LLM


def _cosine(a: list[float], b: list[float]) -> float:
    n = min(len(a), len(b))
    dot = sum(a[i] * b[i] for i in range(n))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def load_corpus(docs_path: str) -> list[tuple[str, str]]:
    docs = []
    for p in sorted(Path(docs_path).glob("*.md")):
        docs.append((p.stem, p.read_text()))
    return docs


class DenseRetriever:
    """Implements the Retriever port using embeddings."""

    def __init__(self, llm: LLM, docs_path: str, embed_model: str):
        self._llm = llm
        self._embed_model = embed_model
        self._docs = load_corpus(docs_path)
        self._vectors = llm.embed([body for _, body in self._docs], model=embed_model)

    def retrieve(self, query: str, *, k: int = 4) -> list[Citation]:
        qv = self._llm.embed([query], model=self._embed_model)[0]
        scored = []
        for (doc_id, body), vec in zip(self._docs, self._vectors, strict=True):
            scored.append((_cosine(qv, vec), doc_id, body))
        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for score, doc_id, body in scored[:k]:
            out.append(
                Citation(
                    source_id=doc_id,
                    source_type="doc",
                    snippet=body.strip().replace("\n", " ")[:300],
                    score=round(float(score), 4),
                )
            )
        return out
