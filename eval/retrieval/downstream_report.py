"""Environment-specific downstream outcomes; missing measurements remain explicit."""

import json
from pathlib import Path
from statistics import mean
from eval.retrieval.downstream import MODES


def summarize(rows):
    report = []
    for mode in MODES:
        values = [r for r in rows if r["mode"] == mode]
        if not values:
            report.append(dict(mode=mode, status="not run"))
            continue
        if len({r["prompt_id"] for r in values}) != len(values):
            raise ValueError("Duplicate downstream prompt/mode")
        travel = [r["mean_daily_travel_minutes"] for r in values if r["mean_daily_travel_minutes"] is not None]
        selection = [r["selection_fallback"] for r in values if r["selection_fallback"] is not None]
        report.append(
            dict(
                mode=mode,
                status="complete" if len(values) == 10 else "incomplete",
                n=len(values),
                plan_error_rate=mean(r["plan_error"] for r in values),
                distinct_neighborhoods=mean(r["distinct_neighborhoods"] for r in values),
                interest_coverage=mean(r["interest_coverage"] for r in values),
                mean_daily_travel_minutes=mean(travel) if travel else None,
                travel_n=len(travel),
                selection_fallback_rate=mean(selection) if selection else None,
                selection_n=len(selection),
            )
        )
    return report


def main():
    path = Path("eval/results/downstream-retrieval.jsonl")
    report = summarize([json.loads(line) for line in path.read_text().splitlines()])
    path.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    lines = [
        "# Local downstream experiment",
        "",
        "Ten fixed prompts per mode, one seed (42), local Ollama. Hotels are synthetic. Missing travel/selection data is excluded from those means and its denominator is shown. This small experiment does not establish causality.",
        "",
        "| Mode | Status | n | Plan error rate | Neighborhoods | Interest coverage | Daily travel min (n) | Selection fallback rate (n) |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for r in report:
        if r["status"] == "not run":
            lines.append(f"| {r['mode']} | not run | 0 | — | — | — | — | — |")
        else:
            lines.append(
                f"| {r['mode']} | {r['status']} | {r['n']} | {r['plan_error_rate']:.3f} | {r['distinct_neighborhoods']:.3f} | {r['interest_coverage']:.3f} | {r['mean_daily_travel_minutes']} ({r['travel_n']}) | {r['selection_fallback_rate']} ({r['selection_n']}) |"
            )
    path.with_suffix(".md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
