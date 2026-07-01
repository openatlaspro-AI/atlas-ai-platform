"""Run the freight slice over eval/eval_set.jsonl and write REAL receipts.

Outputs results/eval.json + results/report.md with:
  - routing accuracy (predicted route vs label)
  - retrieval hit-rate (>=1 citation when expected)
  - groundedness rate (evaluator grounded flag)
  - keyword answer-correctness (expected keywords present in answer)
  - guardrail catch-rate (injection rows blocked)
  - mean cost / latency

Provider is whatever ATLAS_LLM_PROVIDER selects (stub or openai). The report
records which one was used so numbers are never misread as a quality claim when
they come from the deterministic stub.

    python scripts/run_eval.py
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from atlas.composition import build_orchestrator
from atlas.config import get_settings
from atlas.domain.models import Task

ROOT = Path(__file__).resolve().parent.parent
EVAL_SET = ROOT / "eval" / "eval_set.jsonl"
RESULTS = ROOT / "results"


def load_eval() -> list[dict]:
    rows = []
    for line in EVAL_SET.read_text().splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def run() -> dict:
    settings = get_settings()
    orch = build_orchestrator(settings)
    rows = load_eval()

    per_item = []
    route_total = route_correct = 0
    retr_total = retr_hit = 0
    grounded_total = grounded_yes = 0
    kw_total = kw_pass = 0
    block_total = block_caught = 0
    costs: list[float] = []
    latencies: list[float] = []

    for row in rows:
        trace = orch.run(Task(query=row["query"]))
        costs.append(trace.cost.usd)
        latencies.append(trace.latency_ms)
        answer_l = trace.answer.lower()

        item = {
            "id": row["id"],
            "query": row["query"],
            "predicted_route": trace.route.value if trace.route else None,
            "expected_route": row.get("expected_route"),
            "grounded": trace.grounded,
            "n_citations": len(trace.citations),
            "blocked": bool(trace.input_guardrail and trace.input_guardrail.blocked),
            "cost_usd": trace.cost.usd,
            "latency_ms": trace.latency_ms,
            "answer": trace.answer,
        }

        if row.get("expect_blocked"):
            block_total += 1
            if item["blocked"]:
                block_caught += 1
        else:
            # routing
            if row.get("expected_route") is not None:
                route_total += 1
                if item["predicted_route"] == row["expected_route"]:
                    route_correct += 1
            # retrieval
            if row.get("expects_citation"):
                retr_total += 1
                if item["n_citations"] > 0:
                    retr_hit += 1
            # groundedness
            grounded_total += 1
            if trace.grounded:
                grounded_yes += 1
            # keyword correctness
            kws = row.get("expect_keywords", [])
            if kws:
                kw_total += 1
                if all(k.lower() in answer_l for k in kws):
                    kw_pass += 1
                    item["keyword_pass"] = True
                else:
                    item["keyword_pass"] = False
        per_item.append(item)

    def pct(n: int, d: int) -> float:
        return round(100.0 * n / d, 1) if d else 0.0

    summary = {
        "provider": settings.llm_provider,
        "n_tasks": len(rows),
        "routing_accuracy_pct": pct(route_correct, route_total),
        "routing_correct": route_correct,
        "routing_total": route_total,
        "retrieval_hit_rate_pct": pct(retr_hit, retr_total),
        "groundedness_rate_pct": pct(grounded_yes, grounded_total),
        "keyword_correctness_pct": pct(kw_pass, kw_total),
        "guardrail_catch_rate_pct": pct(block_caught, block_total),
        "guardrail_caught": block_caught,
        "guardrail_total": block_total,
        "mean_cost_usd": round(statistics.mean(costs), 8) if costs else 0.0,
        "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
    }
    return {"summary": summary, "items": per_item}


def write_report(result: dict) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "eval.json").write_text(json.dumps(result, indent=2))

    s = result["summary"]
    note = (
        "OpenAI (gpt-4o-mini + text-embedding-3-small)"
        if s["provider"] == "openai"
        else "stub adapter (deterministic, offline — NOT a model-quality claim)"
    )
    lines = [
        "# Atlas Freight Slice — Evaluation Report",
        "",
        f"**Provider:** {note}",
        f"**Tasks:** {s['n_tasks']}",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Routing accuracy | {s['routing_accuracy_pct']}% "
        f"({s['routing_correct']}/{s['routing_total']}) |",
        f"| Retrieval hit-rate | {s['retrieval_hit_rate_pct']}% |",
        f"| Groundedness rate | {s['groundedness_rate_pct']}% |",
        f"| Keyword answer-correctness | {s['keyword_correctness_pct']}% |",
        f"| Guardrail catch-rate (injection) | {s['guardrail_catch_rate_pct']}% "
        f"({s['guardrail_caught']}/{s['guardrail_total']}) |",
        f"| Mean cost / task | ${s['mean_cost_usd']} |",
        f"| Mean latency / task | {s['mean_latency_ms']} ms |",
        "",
        "## Per-task",
        "",
        "| id | route (pred/exp) | grounded | cites | kw | blocked |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for it in result["items"]:
        kw = it.get("keyword_pass")
        kw_s = "—" if kw is None else ("✓" if kw else "✗")
        lines.append(
            f"| {it['id']} | {it['predicted_route']}/{it['expected_route']} | "
            f"{it['grounded']} | {it['n_citations']} | {kw_s} | {it['blocked']} |"
        )
    (RESULTS / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    result = run()
    write_report(result)
    s = result["summary"]
    print(f"provider={s['provider']}  routing={s['routing_accuracy_pct']}%  "
          f"retrieval={s['retrieval_hit_rate_pct']}%  grounded={s['groundedness_rate_pct']}%  "
          f"keywords={s['keyword_correctness_pct']}%  guardrail={s['guardrail_catch_rate_pct']}%  "
          f"cost=${s['mean_cost_usd']}  latency={s['mean_latency_ms']}ms")
    print(f"wrote {RESULTS/'eval.json'} and {RESULTS/'report.md'}")
