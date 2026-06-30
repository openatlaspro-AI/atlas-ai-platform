"""`atlas run "question"` — run the freight slice locally (stub or OpenAI)."""

from __future__ import annotations

import argparse
import json
import sys

from atlas.composition import build_orchestrator
from atlas.config import get_settings
from atlas.domain.models import Task


def _run(query: str, as_json: bool) -> int:
    settings = get_settings()
    orch = build_orchestrator(settings)
    trace = orch.run(Task(query=query))

    if as_json:
        print(json.dumps(trace.model_dump(), indent=2, default=str))
        return 0

    print(f"\nQ: {query}\n")
    print(f"A: {trace.answer}\n")
    print("-" * 60)
    print(f"route       : {trace.route.value if trace.route else 'n/a'}")
    print(f"model_used  : {trace.model_used}  ({trace.model_reason})")
    print(f"grounded    : {trace.grounded}")
    print(f"citations   : {len(trace.citations)}")
    for c in trace.citations:
        print(f"   - [{c.source_id}] ({c.source_type}, score={c.score})")
    print(f"retries     : {trace.retries}")
    print(f"cost_usd    : {trace.cost.usd}  tokens={trace.cost.total_tokens}")
    print(f"latency_ms  : {trace.latency_ms}")
    print(f"trace_id    : {trace.trace_id}")
    print(f"provider    : {settings.llm_provider}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="atlas", description="Atlas AI Platform CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="run the freight-ops slice on a question")
    run_p.add_argument("query", help="the freight-ops question")
    run_p.add_argument("--json", action="store_true", help="emit the full trace as JSON")
    args = parser.parse_args(argv)

    if args.command == "run":
        return _run(args.query, args.json)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
