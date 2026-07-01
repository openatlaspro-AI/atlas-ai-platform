"""Orchestrator: the pure control flow of the vertical slice.

   guardrails(in) -> route(classify) -> workload(retrieve) -> synthesize
   -> critic(groundedness) -> retry<=2 -> guardrails(out) -> evaluate

The orchestrator depends only on ports + injected callables, so it runs
identically against the stub LLM (CI/tests) and OpenAI (real). The freight
workload is injected as a `WorkloadPort`-shaped object.
"""

from __future__ import annotations

from typing import Protocol

from atlas.domain.evaluator import GroundednessEvaluator
from atlas.domain.guardrails import Guardrails
from atlas.domain.model_router import ModelRouter
from atlas.domain.models import (
    AgentStep,
    Citation,
    Route,
    Task,
    Trace,
)
from atlas.domain.observability import SpanTree


class Workload(Protocol):
    """A workload classifies a query and retrieves evidence for it."""

    def classify(self, query: str) -> Route:
        ...

    def gather(self, query: str, route: Route, *, k: int) -> list[Citation]:
        ...


_SYNTH_SYSTEM = (
    "You are a freight-operations analyst. Answer ONLY from the provided evidence. "
    "Cite sources inline as [source_id]. If the evidence is insufficient, say so plainly."
)


def _build_synth_prompt(query: str, citations: list[Citation]) -> str:
    if not citations:
        evidence = "(no evidence retrieved)"
    else:
        evidence = "\n".join(f"[{c.source_id}] {c.snippet}" for c in citations)
    return f"EVIDENCE:\n{evidence}\n\nQUESTION: {query}\n\nGrounded answer:"


class Orchestrator:
    def __init__(
        self,
        *,
        router: ModelRouter,
        workload: Workload,
        guardrails: Guardrails,
        evaluator: GroundednessEvaluator,
        retrieval_k: int = 4,
        max_retries: int = 2,
    ):
        self._router = router
        self._workload = workload
        self._guardrails = guardrails
        self._evaluator = evaluator
        self._k = retrieval_k
        self._max_retries = max_retries

    def run(self, task: Task) -> Trace:
        tree = SpanTree()
        trace = Trace(task_id=task.task_id, query=task.query)

        with tree.span("orchestrate") as root:
            root.set("task_id", task.task_id)

            # 1. Input guardrails.
            with tree.span("guardrail.input", root.span_id):
                safe_query, in_finding = self._guardrails.check_input(task.query)
                trace.input_guardrail = in_finding
            trace.steps.append(
                AgentStep(name="guardrail.input", detail=f"risk={in_finding.risk.value}")
            )
            if in_finding.blocked:
                trace.answer = (
                    "Request blocked by input guardrails (possible prompt injection)."
                )
                trace.error = "blocked_by_input_guardrail"
                blocked = True
            else:
                blocked = False

            if not blocked:
                self._handle(task, trace, tree, root, safe_query)

        return self._finalize(trace, tree)

    def _handle(self, task, trace, tree, root, safe_query) -> None:
        """Route -> gather -> synth/critic retry -> output guard. Inside root span."""
        # 2. Classify route.
        with tree.span("route.classify", root.span_id) as cs:
            route = self._workload.classify(safe_query)
            trace.route = route
            cs.set("route", route.value)
        trace.steps.append(AgentStep(name="route.classify", detail=route.value))

        # 3. Retrieve evidence.
        with tree.span("workload.gather", root.span_id) as gs:
            citations = self._workload.gather(safe_query, route, k=self._k)
            gs.set("n_citations", len(citations))
        trace.citations = citations
        trace.steps.append(
            AgentStep(name="workload.gather", detail=f"{len(citations)} citations")
        )

        # 4. Synthesize with critic + retry loop.
        answer = ""
        grounded = False
        attempt = 0
        while True:
            with tree.span(f"synthesize.attempt.{attempt}", root.span_id) as ss:
                prompt = _build_synth_prompt(safe_query, citations)
                result, decision, tried = self._router.complete_with_fallback(
                    prompt, step="synthesis", query=safe_query, system=_SYNTH_SYSTEM
                )
                answer = result.text
                trace.model_used = decision.model
                trace.model_reason = decision.reason
                ss.set("model", decision.model)
                ss.set("models_tried", tried)
                ss.add_cost(result.cost)

            # Critic checks groundedness of THIS answer against evidence.
            with tree.span(f"critic.attempt.{attempt}", root.span_id) as cr:
                interim = trace.model_copy(update={"answer": answer})
                verdict = self._evaluator.evaluate(interim)
                grounded = verdict.grounded
                cr.set("grounded", grounded)
                cr.set("groundedness_score", verdict.groundedness_score)
            trace.steps.append(
                AgentStep(
                    name=f"critic.attempt.{attempt}",
                    detail=f"grounded={grounded} score={verdict.groundedness_score}",
                )
            )

            if grounded or attempt >= self._max_retries:
                break
            attempt += 1

        trace.answer = answer
        trace.grounded = grounded
        trace.retries = attempt
        if not grounded:
            trace.answer = (
                answer + "\n\n[low-confidence: answer not fully grounded in evidence]"
            )

        # 5. Output guardrails.
        with tree.span("guardrail.output", root.span_id):
            scrubbed, out_finding = self._guardrails.check_output(trace.answer)
            trace.answer = scrubbed
            trace.output_guardrail = out_finding
        trace.steps.append(
            AgentStep(name="guardrail.output", detail=f"redactions={out_finding.redactions}")
        )

    def _finalize(self, trace: Trace, tree: SpanTree) -> Trace:
        trace.spans = tree.export()
        trace.cost = tree.total_cost()
        trace.latency_ms = tree.total_duration_ms()
        # 6. Final evaluation receipt.
        trace.verdict = self._evaluator.evaluate(trace)
        return trace
