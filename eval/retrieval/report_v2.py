"""Separate-source exploratory reports with paired query-level bootstrap intervals."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
from eval.retrieval.statistics import source_groups, bootstrap, paired_difference


def mode_health(rows):
    result = {}
    for field, label in [('fts_empty', 'empty_fts_rate'), ('hybrid_differs_from_vector', 'hybrid_differs_rate')]:
        values = [r.get('mode_health', {}).get(field) for r in rows]
        values = [v for v in values if v is not None]
        result[label] = sum(values)/len(values) if values else None
        result[label+'_n'] = len(values)
    return result


def health_text(value):
    return 'not measured / n/a' if value is None else f'{value:.3f}'


def summarize(records):
    result = []
    for (track, source), rows in source_groups(records).items():
        modes = defaultdict(list)
        for row in rows:
            modes[row["mode"]].append(row)
        baseline = {r["query_id"]: r["metrics"]["ndcg@10"] for r in modes.get("vector", [])}
        for mode, values in sorted(modes.items()):
            ids = [r["query_id"] for r in values]
            if len(set(ids)) != len(ids):
                raise ValueError("Duplicate query/mode: isolate one corpus/config run")
            metrics = {key: bootstrap([r["metrics"][key] for r in values]) for key in values[0]["metrics"]}
            candidate = {r["query_id"]: r["metrics"]["ndcg@10"] for r in values}
            diff = paired_difference(candidate, baseline) if mode != "vector" and set(candidate) == set(baseline) else None
            slices = {}
            for axis in ("city", "category", "neighborhood", "query_type"):
                groups = defaultdict(list)
                for row in values:
                    groups[row.get(axis) or "unknown"].append(row)
                slices[axis] = {
                    label: dict(n=len(items), mode_health=mode_health(items), metrics={k: bootstrap([r["metrics"][k] for r in items]) for k in metrics})
                    for label, items in groups.items()
                }
            div = {
                key: bootstrap([r["diversity"][key] for r in values if r["diversity"][key] is not None])
                for key in ("neighborhoods", "categories", "mean_pairwise_similarity")
            }
            result.append(
                dict(
                    track=track,
                    source=source,
                    mode=mode,
                    mode_health=mode_health(values),
                    n=len(values),
                    errors=sum(bool(r.get("error")) for r in values),
                    metrics=metrics,
                    diversity=div,
                    latency_ms=dict(
                        p50=float(np.median([r["latency_ms"] for r in values])),
                        p95=float(np.quantile([r["latency_ms"] for r in values], 0.95)),
                    ),
                    paired_ndcg_difference=diff,
                    slices=slices,
                    paired_metrics={
                        key: paired_difference(
                            {r["query_id"]: r["metrics"][key] for r in values}, {r["query_id"]: r["metrics"][key] for r in modes["vector"]}
                        )
                        for key in metrics
                    }
                    if mode != "vector" and set(candidate) == set(baseline)
                    else {},
                    inference="exploratory; intervals not corrected for multiple comparisons",
                )
            )
    return result


def render(report):
    lines = [
        "| Track | Label source | Mode | n | Errors | nDCG@10 [95% CI] | Difference vs vector [95% CI] | p50/p95 ms | empty_fts_rate | Hybrid differs rate | Neighborhoods@10 | Categories@10 | Mean pairwise similarity |",
        "|---|---|---|---:|---:|---|---|---|---|---|---|---|---|",
    ]
    for r in report:
        m = r["metrics"]["ndcg@10"]
        d = r["paired_ndcg_difference"]
        difference = f"{d['mean']:.3f} [{d['low']:.3f}, {d['high']:.3f}] ({d['direction']})" if d else "not run / baseline"
        lines.append(
            f"| {r['track']} | {r['source']} | {r['mode']} | {r['n']} | {r['errors']} | {m['mean']:.3f} [{m['low']:.3f}, {m['high']:.3f}] | {difference} | {r['latency_ms']['p50']:.1f}/{r['latency_ms']['p95']:.1f} | {health_text(r.get('mode_health', {}).get('empty_fts_rate'))} | {health_text(r.get('mode_health', {}).get('hybrid_differs_rate'))} | {health_text(r['diversity']['neighborhoods'].get('mean'))} | {health_text(r['diversity']['categories'].get('mean'))} | {health_text((r['diversity']['mean_pairwise_similarity'] or {}).get('mean'))} |"
        )
    lines += [
        "",
        "Header-text rerank is exploratory and silver-biased. Prose header and parent-window results are provisional until prose-label-queue.csv is labeled.",
        "Exploratory comparisons; intervals are not corrected for multiple comparisons. Silver and gold are never averaged.",
        "Places held-out gold: not run; pending M18 and R2b. No production default is selected from this report.",
    ]
    return "\n".join(lines) + "\n"


def render_slices(report):
    lines = [
        "# Exploratory per-slice retrieval metrics",
        "",
        "95% bootstrap intervals and paired differences are in the JSON report. Intervals are not multiplicity-corrected.",
        "",
    ]
    for row in report:
        lines += [f"## {row['track']}, {row['source']}, {row['mode']}", ""]
        for axis, groups in row["slices"].items():
            lines += [
                f"Slice: {axis}",
                "",
                "| Slice | n | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR | nDCG@10 | empty_fts_rate | Hybrid differs rate |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---|---|",
            ]
            for label, group in sorted(groups.items()):
                values = " | ".join(
                    f"{group['metrics'][metric]['mean']:.3f}"
                    for metric in ("recall@1", "recall@3", "recall@5", "recall@10", "mrr", "ndcg@10")
                )
                lines.append(f"| {label} | {group['n']} | {values} | {health_text(group.get('mode_health', {}).get('empty_fts_rate'))} | {health_text(group.get('mode_health', {}).get('hybrid_differs_rate'))} |")
            lines.append("")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="eval/results/retrieval-v2-runs.jsonl")
    parser.add_argument("--output", default="eval/results/retrieval-v2.json")
    parser.add_argument("--prose", help="Optional separate prose run file")
    args = parser.parse_args()
    rows = [json.loads(line) for line in Path(args.input).read_text().splitlines()]
    prose = args.prose or ("eval/results/prose-v2-runs.jsonl" if args.input == "eval/results/retrieval-v2-runs.jsonl" else None)
    if prose and Path(prose).exists():
        rows.extend(json.loads(line) for line in Path(prose).read_text().splitlines())
    report = summarize(rows)
    Path(args.output).write_text(json.dumps(report, indent=2) + "\n")
    Path(args.output).with_suffix(".md").write_text(render(report))
    Path(args.output).with_name(Path(args.output).stem + "-slices.md").write_text(render_slices(report))
    print(render(report))


if __name__ == "__main__":
    main()
