"""Dev-only selection and one-shot held-out comparison, enabled after M18 review."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean
from eval.retrieval.statistics import paired_difference


def select_dev(records, dev_ids):
    if not records or any(r["source"] != "gold" or r["track"] != "places" or r["query_id"] not in dev_ids for r in records):
        raise ValueError("Selection accepts places gold dev records only; test/silver leakage rejected")
    modes = {}
    for row in records:
        values = modes.setdefault(row["mode"], {})
        if row["query_id"] in values:
            raise ValueError("Duplicate dev query/mode")
        values[row["query_id"]] = row["metrics"]["ndcg@10"]
    if "vector" not in modes or any(set(values) != set(dev_ids) for values in modes.values()):
        raise ValueError("Every mode needs the same complete dev set and vector baseline")
    return min(modes, key=lambda name: (-mean(modes[name].values()), name))


def compare_test(records, test_ids, winner):
    if any(
        r["source"] != "gold" or r["track"] != "places" or r["query_id"] not in test_ids or r["mode"] not in {winner, "vector"}
        for r in records
    ):
        raise ValueError("Held-out report accepts only locked winner and vector on test gold")
    modes = {winner: {}, "vector": {}}
    for row in records:
        if row["query_id"] in modes[row["mode"]]:
            raise ValueError("Duplicate test query/mode")
        modes[row["mode"]][row["query_id"]] = row["metrics"]["ndcg@10"]
    if any(set(values) != set(test_ids) for values in modes.values()):
        raise ValueError("Incomplete held-out pairs")
    return paired_difference(modes[winner], modes["vector"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["select", "test"])
    parser.add_argument("--review", required=True)
    parser.add_argument("--records", required=True)
    parser.add_argument("--lock", default="eval/results/gold-winner-lock.json")
    parser.add_argument("--output", default="eval/results/gold-primary-test.json")
    args = parser.parse_args()
    raw = Path(args.review).read_bytes()
    review = json.loads(raw)
    if review.get("status") != "approved M18":
        raise ValueError("M18 human review is not approved")
    split = review["splits"]["places"]
    dev = set(split["dev"])
    test = set(split["test"])
    if not dev or not test or dev & test:
        raise ValueError("Nonempty disjoint dev/test sets required")
    digest = hashlib.sha256(raw).hexdigest()
    records = [json.loads(line) for line in Path(args.records).read_text().splitlines()]
    if args.phase == "select":
        result = dict(winner=select_dev(records, dev), review_sha256=digest, metric="ndcg@10", source="gold", track="places")
        with Path(args.lock).open("x") as handle:
            json.dump(result, handle, indent=2)
    else:
        lock = json.loads(Path(args.lock).read_text())
        if lock["review_sha256"] != digest:
            raise ValueError("Review/split changed after dev selection")
        result = dict(lock, comparison=compare_test(records, test, lock["winner"]), primary=True)
        with Path(args.output).open("x") as handle:
            json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
