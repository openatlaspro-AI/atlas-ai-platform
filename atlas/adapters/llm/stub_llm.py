"""Deterministic offline LLM adapter — the default for tests/CI/demo.

It satisfies the LLM port exactly like the OpenAI adapter, so the whole platform
runs offline with reproducible output. The stub "synthesizes" by extracting and
echoing the strongest evidence lines from the prompt, so groundedness behaves
realistically (grounded when evidence is relevant, low-confidence when not).
Embeddings are a deterministic hashed bag-of-words vector — cheap but stable, so
dense retrieval has signal without a network call.
"""

from __future__ import annotations

import hashlib
import re

from atlas.domain.models import Cost
from atlas.domain.ports import LLMResult

_EMBED_DIM = 256
_WORD = re.compile(r"[a-z0-9]+")


def _hashed_embedding(text: str, dim: int = _EMBED_DIM) -> list[float]:
    vec = [0.0] * dim
    for tok in _WORD.findall(text.lower()):
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    norm = sum(v * v for v in vec) ** 0.5
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


class StubLLM:
    """Implements the LLM port deterministically, no network."""

    name = "stub"

    def complete(self, prompt: str, *, model: str, system: str | None = None) -> LLMResult:
        answer = self._synthesize(prompt)
        # Deterministic "token" accounting based on text length; zero dollars.
        prompt_tokens = max(1, len(prompt) // 4)
        completion_tokens = max(1, len(answer) // 4)
        cost = Cost(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, usd=0.0)
        return LLMResult(answer, cost, f"stub:{model}")

    def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        return [_hashed_embedding(t) for t in texts]

    # --- deterministic synthesis -------------------------------------------------

    def _synthesize(self, prompt: str) -> str:
        evidence_lines, question = self._parse(prompt)
        if not evidence_lines or evidence_lines == ["(no evidence retrieved)"]:
            return (
                "I could not find supporting evidence for this question in the "
                "available freight policy docs or operations warehouse."
            )
        q_tokens = set(_WORD.findall(question.lower()))
        scored = []
        for line in evidence_lines:
            src = ""
            m = re.match(r"\[([^\]]+)\]\s*(.*)", line)
            body = line
            if m:
                src, body = m.group(1), m.group(2)
            overlap = len(set(_WORD.findall(body.lower())) & q_tokens)
            scored.append((overlap, src, body))
        scored.sort(key=lambda x: x[0], reverse=True)
        top = [s for s in scored if s[0] > 0][:2] or scored[:1]
        parts = []
        for _, src, body in top:
            cite = f" [{src}]" if src else ""
            parts.append(f"{body.strip()}{cite}")
        return "Based on the freight evidence: " + " ".join(parts)

    @staticmethod
    def _parse(prompt: str) -> tuple[list[str], str]:
        evidence: list[str] = []
        question = ""
        in_evidence = False
        for raw in prompt.splitlines():
            line = raw.strip()
            if line.startswith("EVIDENCE:"):
                in_evidence = True
                continue
            if line.startswith("QUESTION:"):
                in_evidence = False
                question = line[len("QUESTION:"):].strip()
                continue
            if line.startswith("Grounded answer:"):
                continue
            if in_evidence and line:
                evidence.append(line)
        return evidence, question
