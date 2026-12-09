"""Export only newly unjudged prose pairs; never create relevance labels."""

import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", default="eval/results/prose-v2-runs.jsonl")
    parser.add_argument("--output", default="eval/retrieval/new-candidates-v2.csv")
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists() and any(row.get("relevant", "").strip() for row in csv.DictReader(output.open())):
        raise ValueError("Review file contains human judgments; preserve/apply them before generating a new pool")
    known = set()
    for row in csv.DictReader(Path("eval/retrieval/candidates.csv").open()):
        if row.get("relevant", "").strip() in {"0", "1"}:
            known.add((row["query"], row["chunk_id"]))
    for line in Path("eval/retrieval/queries.jsonl").read_text().splitlines():
        q = json.loads(line)
        known.update((q["query"], i) for i in q.get("relevant_chunk_ids", []))
    pairs = {}
    for line in Path(args.runs).read_text().splitlines():
        run = json.loads(line)
        for rank, key in enumerate(run["ranked_ids"], 1):
            pair = (run["query"], key)
            if pair in known:
                continue
            row = pairs.setdefault(pair, dict(source="gold", query=run["query"], chunk_id=key, found_by=[], best_rank=rank, relevant=""))
            row["found_by"].append(run["mode"])
            row["best_rank"] = min(rank, row["best_rank"])
    with Path(args.output).open("w") as handle:
        writer = csv.DictWriter(handle, fieldnames=["source", "query", "chunk_id", "found_by", "best_rank", "relevant"])
        writer.writeheader()
        for _, row in sorted(pairs.items()):
            writer.writerow({**row, "found_by": ",".join(sorted(set(row["found_by"])))})
    print(f"New unlabeled prose pairs: {len(pairs)}; existing judgments preserved. M18 review required.")


if __name__ == "__main__":
    main()
