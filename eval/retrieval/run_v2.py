"""Resumable places silver evaluation; gold requires the later M18 review workflow."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

from eval.retrieval.metrics import evaluate_query
from eval.retrieval.statistics import diversity


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--queries", default="eval/retrieval/silver-places.jsonl")
    parser.add_argument("--output", default="eval/results/retrieval-v2-runs.jsonl")
    parser.add_argument("--modes", nargs="+")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--validity", action="store_true", help="Matched validity suite; separate queries/results, no sweeps or multi-query")
    args = parser.parse_args()
    from backend.db.connect import engine
    from eval.retrieval.places_v2 import configurations, retrieve
    from sqlalchemy import text

    if args.validity:
        from eval.retrieval.places_v2 import validity_modes
        if args.modes:
            parser.error('--validity selects the predeclared modes; omit --modes')
        args.modes = validity_modes()
        if args.queries == 'eval/retrieval/silver-places.jsonl':
            args.queries = 'eval/retrieval/silver-places-validity.jsonl'
        if args.output == 'eval/results/retrieval-v2-runs.jsonl':
            args.output = 'eval/results/retrieval-validity-runs.jsonl'
    configs = configurations()
    selected = args.modes or list(configs)
    if set(selected) - set(configs):
        parser.error("Unknown mode")
    queries = [json.loads(line) for line in Path(args.queries).read_text().splitlines() if line.strip()]
    if any(q["source"] != "silver" for q in queries):
        parser.error("R2a runner accepts silver only; gold selection/test requires M18")
    queries = queries[: args.limit]
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = {r.get("cache_fingerprint", r.get("key")) for r in (json.loads(line) for line in path.read_text().splitlines())} if path.exists() else set()
    with engine.connect() as conn:
        fingerprint = conn.execute(text("SELECT md5(string_agg(row_to_json(p)::text, '' ORDER BY id)) FROM places p")).scalar_one()
        # Include comparison-vector contents, so a re-embed cannot reuse stale scores.
        variants = [
            conn.execute(
                text(f"SELECT md5(string_agg(row_to_json(p)::text, '' ORDER BY place_id)) FROM places_embeddings_{key} p")
            ).scalar_one()
            for key in ("bge_small", "bge_base", "e5_small", "minilm")
        ]
    manifest_path = path.with_suffix(".manifest.json")
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"configurations": {}}
    config_ids = {name: hashlib.sha256(json.dumps(configs[name], sort_keys=True).encode()).hexdigest() for name in selected}
    manifest["configurations"].update({config_ids[name]: configs[name] for name in selected})
    manifest["corpus_fingerprint"] = fingerprint
    manifest["comparison_vector_fingerprints"] = variants
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    for name in selected:
        count = 0
        for query in queries:
            key = hashlib.sha256(json.dumps([name, query, configs[name], fingerprint, variants], sort_keys=True).encode()).hexdigest()
            if key in existing:
                continue
            start = perf_counter()
            error = None
            health = {}
            try:
                with engine.connect() as conn:
                    rows = retrieve(query, configs[name], conn, diagnostics=health)
                ranked = [r["id"] for r in rows]
            except Exception as exc:
                rows = []
                ranked = []
                error = type(exc).__name__
            record = dict(
                cache_fingerprint=key,
                mode_health={k: health.get(k) for k in ("fts_empty", "hybrid_differs_from_vector")},
                track="places",
                source="silver",
                query_id=query["id"],
                query=query["query"],
                city=query["city"],
                category=query["category"],
                neighborhood=query["neighborhood"],
                query_type=query["query_type"],
                mode=name,
                config_id=config_ids[name],
                corpus_fingerprint=fingerprint,
                ranked_ids=ranked,
                metrics=evaluate_query(query["relevant_ids"], ranked),
                diversity=diversity(rows),
                latency_ms=(perf_counter() - start) * 1000,
                error=error,
            )
            with path.open("a") as handle:
                handle.write(json.dumps(record) + "\n")
            count += 1
        print(f"{name}: {count} measured; {len(queries)-count} resumed", flush=True)


if __name__ == "__main__":
    main()
