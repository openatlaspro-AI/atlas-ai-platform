from atlas.domain.model_router import ModelPolicy, ModelRouter
from atlas.domain.models import Cost
from atlas.domain.ports import LLMResult


class _FlakyLLM:
    """Fails on listed models, succeeds otherwise. Records calls."""

    name = "flaky"

    def __init__(self, fail: set[str]):
        self.fail = fail
        self.calls: list[str] = []

    def complete(self, prompt, *, model, system=None):
        self.calls.append(model)
        if model in self.fail:
            raise RuntimeError(f"boom {model}")
        return LLMResult("ok", Cost(prompt_tokens=1, completion_tokens=1, usd=0.0), model)

    def embed(self, texts, *, model):
        return [[0.0] for _ in texts]


def _policy():
    return ModelPolicy(
        cheap_model="cheap",
        strong_model="strong",
        fallback_chain=("strong", "cheap"),
    )


def test_synthesis_routes_to_strong():
    d = _policy().decide(step="synthesis", query="short")
    assert d.tier == "strong"
    assert d.model == "strong"


def test_routine_step_routes_to_cheap():
    d = _policy().decide(step="classify", query="short")
    assert d.tier == "cheap"


def test_long_query_escalates_to_strong():
    d = _policy().decide(step="classify", query="x" * 500)
    assert d.tier == "strong"


def test_fallback_executes_on_failure():
    llm = _FlakyLLM(fail={"strong"})
    router = ModelRouter(llm, _policy())
    result, decision, tried = router.complete_with_fallback(
        "p", step="synthesis", query="q"
    )
    assert result.text == "ok"
    assert tried[0] == "strong"  # chosen first
    assert decision.model == "cheap"  # fell back
    assert "fell back" in decision.reason


def test_all_fail_raises():
    llm = _FlakyLLM(fail={"strong", "cheap"})
    router = ModelRouter(llm, _policy())
    try:
        router.complete_with_fallback("p", step="synthesis", query="q")
        assert False, "expected failure"
    except RuntimeError as e:
        assert "all models failed" in str(e)
