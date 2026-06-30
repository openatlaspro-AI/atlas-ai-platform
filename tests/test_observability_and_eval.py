from atlas.domain.evaluator import GroundednessEvaluator, groundedness
from atlas.domain.models import Citation, Cost, Trace
from atlas.domain.observability import SpanTree


def test_span_tree_records_cost_and_duration():
    tree = SpanTree()
    with tree.span("root") as root:
        with tree.span("child", root.span_id) as c:
            c.add_cost(Cost(prompt_tokens=10, completion_tokens=5, usd=0.001))
    spans = tree.export()
    assert len(spans) == 2
    assert tree.total_cost().usd == 0.001
    assert tree.total_cost().total_tokens == 15
    assert tree.total_duration_ms() >= 0.0


def test_span_records_error():
    tree = SpanTree()
    try:
        with tree.span("boom"):
            raise ValueError("x")
    except ValueError:
        pass
    assert tree.export()[0].error is not None


def test_cost_addition():
    a = Cost(prompt_tokens=1, completion_tokens=2, usd=0.1)
    b = Cost(prompt_tokens=3, completion_tokens=4, usd=0.2)
    c = a + b
    assert c.prompt_tokens == 4
    assert c.completion_tokens == 6
    assert round(c.usd, 4) == 0.3


def test_groundedness_overlap():
    assert groundedness("toronto detroit carrier ontime", "toronto detroit carrier") > 0.5
    assert groundedness("completely unrelated answer words", "toronto detroit") == 0.0


def test_evaluator_grounded_true():
    trace = Trace(
        answer="Acme has the best on-time rate on the Toronto Detroit lane",
        citations=[
            Citation(
                source_id="sql",
                source_type="sql",
                snippet="Acme on-time rate Toronto Detroit lane best",
            )
        ],
    )
    v = GroundednessEvaluator(threshold=0.3).evaluate(trace)
    assert v.grounded
    assert v.retrieval_hit


def test_evaluator_no_citations_not_grounded():
    trace = Trace(answer="something", citations=[])
    v = GroundednessEvaluator().evaluate(trace)
    assert not v.grounded
    assert not v.retrieval_hit
    assert "no citations retrieved" in v.notes
