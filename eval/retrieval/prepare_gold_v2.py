"""Prepare review files and a fixed split without inventing human queries or labels."""

import argparse
import hashlib
import json
from pathlib import Path
from eval.retrieval.statistics import split_ids


def query_id(query):
    return hashlib.sha256(" ".join(query.casefold().split()).encode()).hexdigest()[:20]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--additional", help="Human-authored JSONL; at least 40 additional queries, after M18")
    parser.add_argument("--output", default="eval/retrieval/gold-v2-review.json")
    args = parser.parse_args()
    original = [json.loads(line) for line in Path("eval/retrieval/queries.jsonl").read_text().splitlines() if line.strip()]
    rows = [dict(id=query_id(r["query"]), source="gold", track="prose", **r) for r in original]
    if args.additional:
        additional = [json.loads(line) for line in Path(args.additional).read_text().splitlines() if line.strip()]
        if len(additional) < 40:
            raise ValueError("M18 requires at least 40 additional human-authored queries")
        for row in additional:
            if row.get("author_type") != "human" or row.get("track") not in {"places", "prose"}:
                raise ValueError("Explicit human authorship and track required")
            rows.append(dict(row, id=query_id(row["query"]), source="gold"))
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate normalized queries would leak across splits")
    splits = {
        track: dict(zip(("dev", "test"), split_ids([r["id"] for r in rows if r["track"] == track]), strict=True))
        for track in ("places", "prose")
    }
    result = dict(
        status="pending M18 review",
        seed=42,
        queries=rows,
        splits=splits,
        notice="Existing prose queries were inspected previously; do not claim they are newly unseen test data. Lock dev winner before future held-out evaluation.",
    )
    Path(args.output).write_text(json.dumps(result, indent=2) + "\n")
    print(f"Prepared {len(rows)} review rows; no labels added; pending M18.")


if __name__ == "__main__":
    main()
