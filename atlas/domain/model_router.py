"""Policy-based model router with an ordered fallback chain.

Maps task *signals* (complexity, kind of step) to a model tier, returning the
chosen model plus a human-readable reason. On provider error/timeout it walks a
fallback chain so a transient failure on the strong tier degrades gracefully
rather than failing the task.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from atlas.domain.ports import LLM, LLMResult


@dataclass
class RoutingDecision:
    model: str
    reason: str
    tier: str


@dataclass
class ModelPolicy:
    """Tier definitions + complexity threshold + fallback order."""

    cheap_model: str
    strong_model: str
    # Step kinds that always warrant the strong tier.
    strong_steps: tuple[str, ...] = ("synthesis",)
    # Token-length heuristic: queries longer than this escalate to strong.
    complexity_chars: int = 280
    fallback_chain: tuple[str, ...] = field(default_factory=tuple)

    def decide(self, *, step: str, query: str) -> RoutingDecision:
        if step in self.strong_steps:
            return RoutingDecision(
                self.strong_model, f"step '{step}' requires the strong tier", "strong"
            )
        if len(query) > self.complexity_chars:
            return RoutingDecision(
                self.strong_model,
                f"query length {len(query)}>{self.complexity_chars} => strong tier",
                "strong",
            )
        return RoutingDecision(
            self.cheap_model, f"step '{step}' is routine => cheap tier", "cheap"
        )

    def chain_for(self, chosen: str) -> list[str]:
        """Ordered models to try, starting with `chosen`, then distinct fallbacks."""
        ordered = [chosen]
        for m in self.fallback_chain:
            if m not in ordered:
                ordered.append(m)
        # Always make sure the cheap model is a final safety net.
        if self.cheap_model not in ordered:
            ordered.append(self.cheap_model)
        return ordered


class ModelRouter:
    """Selects a model and executes with fallback on failure."""

    def __init__(self, llm: LLM, policy: ModelPolicy):
        self._llm = llm
        self._policy = policy

    def route(self, *, step: str, query: str) -> RoutingDecision:
        return self._policy.decide(step=step, query=query)

    def complete_with_fallback(
        self, prompt: str, *, step: str, query: str, system: str | None = None
    ) -> tuple[LLMResult, RoutingDecision, list[str]]:
        """Try the chosen model, then fall back. Returns (result, decision, attempts)."""
        decision = self.route(step=step, query=query)
        attempts: list[str] = []
        last_err: Exception | None = None
        for model in self._policy.chain_for(decision.model):
            attempts.append(model)
            try:
                result = self._llm.complete(prompt, model=model, system=system)
                if model != decision.model:
                    decision = RoutingDecision(
                        model, decision.reason + f" | fell back to {model}", decision.tier
                    )
                return result, decision, attempts
            except Exception as exc:  # noqa: BLE001 — fallback is the whole point
                last_err = exc
                continue
        raise RuntimeError(f"all models failed (tried {attempts}): {last_err}")
