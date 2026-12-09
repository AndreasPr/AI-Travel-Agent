"""Explicit local-model experiment; records timings, not prompts or user identifiers."""

import argparse
import asyncio
import json
from pathlib import Path
from time import perf_counter

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from backend.observability import telemetry
from backend.agent.loop import Agent
from backend.agent.models import ChatRequest
from backend.agent.store import PostgresTripStore
from backend.agent.providers import provider_for
from backend.llm.config import load_config

PROMPT = (
    "Plan five days in Lisbon from 2027-04-10 through 2027-04-14 under $1,500 USD, "
    "with museums and food. Use synthetic hotel quotes and leave unknown activity costs unpriced."
)


async def measure(runs):
    exporter = InMemorySpanExporter()
    telemetry.configure(exporter)
    cfg = load_config()
    # Explicit provider filtering forbids a hosted-model fallback.
    for spec in cfg["providers"]["ollama"]["models"].values():
        spec.setdefault("generation_options", {})["seed"] = 42
    agent = Agent(store=PostgresTripStore(), config=cfg, providers=lambda role: provider_for(role, cfg, "ollama"))
    output = []
    try:
        for index in range(runs + 1):
            exporter.clear()
            start = perf_counter()
            result = await agent.chat(ChatRequest(message=PROMPT))
            spans = exporter.get_finished_spans()
            rows = [
                dict(
                    name=s.name,
                    span_id=format(s.context.span_id, "016x"),
                    parent_id=format(s.parent.span_id, "016x") if s.parent else None,
                    start_ns=s.start_time,
                    end_ns=s.end_time,
                    duration_ms=(s.end_time - s.start_time) / 1e6,
                )
                for s in spans
            ]
            record = dict(
                run=index,
                warm=index > 0,
                seconds=perf_counter() - start,
                itinerary=bool(result.itinerary),
                errors=[i.get("name") for i in result.issues if i.get("severity") == "error"],
                spans=rows,
            )
            output.append(record)
            print(json.dumps({k: v for k, v in record.items() if k != "spans"}), flush=True)
    finally:
        agent.runtime.close()
    return dict(
        provider="ollama",
        seed=42,
        warmup_runs=1,
        measured_runs=runs,
        note="Nested spans overlap; do not sum concurrent child durations as wall time.",
        runs=output,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--output", default="eval/results/pipeline-attribution.json")
    args = parser.parse_args()
    result = asyncio.run(measure(args.runs))
    Path(args.output).write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
