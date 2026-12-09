"""Summarize nested candidate spans without summing parallel calls as wall time."""

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean


def main():
    source = Path("eval/results/pipeline-attribution.json")
    data = json.loads(source.read_text())
    aggregate = defaultdict(list)
    walls = []
    for run in data["runs"]:
        if not run["warm"]:
            continue
        spans = run["spans"]
        lookup = {s["span_id"]: s for s in spans}
        for s in spans:
            cur = s
            while cur and cur["name"] != "agent.pipeline.candidates":
                cur = lookup.get(cur["parent_id"])
            if cur:
                aggregate[s["name"]].append(s["duration_ms"])
            if s["name"] == "agent.pipeline.candidates":
                walls.append(s["duration_ms"])
    lines = [
        "# Warm pipeline attribution",
        "",
        f"Warm plans: {len(walls)}. Candidates wall mean: {mean(walls):.3f} ms; range {min(walls):.3f}–{max(walls):.3f} ms.",
        "",
        "| Span | Observations | Mean ms |",
        "|---|---:|---:|",
    ]
    for name, values in sorted(aggregate.items()):
        lines.append(f"| {name} | {len(values)} | {mean(values):.3f} |")
    lines += [
        "",
        "Child spans overlap and the two search calls run concurrently. Do not add these means to obtain wall time.",
        "The earlier approximately 7.7-second figure was not reproduced. These measurements cannot retrospectively assign its cause.",
        "The MMR profile separately measures the scalar-to-vectorized change; connection setup, ledger serialization/inserts, output serialization and sanitization are shown here.",
        "Thread-pool tracing context was missing and is now propagated. This is a tracing defect fix, not a retrieval-ranking change.",
    ]
    target = source.with_suffix(".md")
    target.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
