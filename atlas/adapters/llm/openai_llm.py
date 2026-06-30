"""Real OpenAI chat + embeddings adapter. Implements the LLM port.

Pricing table is used for honest per-call USD accounting. Only used when
ATLAS_LLM_PROVIDER=openai; tests/CI never instantiate this.
"""

from __future__ import annotations

from openai import OpenAI

from atlas.domain.models import Cost
from atlas.domain.ports import LLMResult

# USD per 1M tokens (as of 2026-06; update when pricing changes).
_PRICING = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "text-embedding-3-small": (0.02, 0.0),
}


def _price(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    pin, pout = _PRICING.get(model, (0.0, 0.0))
    return round((prompt_tokens * pin + completion_tokens * pout) / 1_000_000, 8)


class OpenAILLM:
    """Implements the LLM port against the OpenAI API."""

    name = "openai"

    def __init__(self, api_key: str):
        self._client = OpenAI(api_key=api_key)

    def complete(self, prompt: str, *, model: str, system: str | None = None) -> LLMResult:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = self._client.chat.completions.create(
            model=model, messages=messages, temperature=0.0
        )
        text = resp.choices[0].message.content or ""
        usage = resp.usage
        pt = usage.prompt_tokens if usage else 0
        ct = usage.completion_tokens if usage else 0
        cost = Cost(prompt_tokens=pt, completion_tokens=ct, usd=_price(model, pt, ct))
        return LLMResult(text, cost, model)

    def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        resp = self._client.embeddings.create(model=model, input=texts)
        return [d.embedding for d in resp.data]
