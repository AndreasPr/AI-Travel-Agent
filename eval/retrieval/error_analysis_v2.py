"""Worst-query triage hypotheses, explicitly awaiting human cause confirmation."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from eval.retrieval.statistics import source_groups


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="eval/results/retrieval-v2-runs.jsonl")
    parser.add_argument("--output", default="eval/results/retrieval-v2-errors.md")
    args = parser.parse_args()
    records = [json.loads(line) for line in Path(args.input).read_text().splitlines()]
    lines = [
        "# Exploratory error triage",
        "",
        "Cause categories below are unverified triage hypotheses, not human labels. Review source text and labels before accepting them.",
        "Best means highest observed nDCG on this source, not a selected production default or held-out gold winner.",
        "",
    ]
    for (track, source), rows in source_groups(records).items():
        modes = defaultdict(list)
        for row in rows:
            modes[row["mode"]].append(row)
        best = min(modes, key=lambda name: (-mean(r["metrics"]["ndcg@10"] for r in modes[name]), name))
        lines += [f"## {track}, {source}: {best}", ""]
        for row in sorted(modes[best], key=lambda r: (r["metrics"]["ndcg@10"], r["query_id"]))[:20]:
            cause = "vague query" if len(row["query"].split()) < 4 else "synonym miss"
            if row.get("error"):
                cause = "label error / execution failure review"
            lines.append(
                f"- {row['query_id']} — {row['query']} — nDCG={row['metrics']['ndcg@10']:.3f}; {cause} (unverified; inspect ranked IDs and judgments)."
            )
    Path(args.output).write_text("\n".join(lines) + "\n")
    print(f"Wrote {args.output}; cause hypotheses require human review.")


if __name__ == "__main__":
    main()
