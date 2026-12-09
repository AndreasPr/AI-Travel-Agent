"""Existing human chunk judgments; ranking and returned-context experiments separated."""

import argparse
import hashlib
import importlib
import json
from pathlib import Path
from time import perf_counter

from eval.retrieval.metrics import evaluate_query
from eval.retrieval.modes import MODE_SPECS, mode_parameters
from eval.retrieval.statistics import diversity
from backend.rag.retrieval.hybrid import RuleBasedQueryRewriter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="eval/results/prose-v2-runs.jsonl")
    args = parser.parse_args()
    from backend.db.connect import engine
    from backend.db.models import DocumentChunk
    from sqlalchemy import select

    search = importlib.import_module("backend.rag.search")
    context = importlib.import_module("backend.rag.context")
    queries = [json.loads(x) for x in Path("eval/retrieval/queries.jsonl").read_text().splitlines() if x.strip()]
    with engine.connect() as conn:
        existing = {r.chunk_id: r.embedding for r in conn.execute(select(DocumentChunk.chunk_id, DocumentChunk.embedding))}
    missing = sorted({i for q in queries for i in q.get("relevant_chunk_ids", [])} - existing.keys())
    if missing:
        raise ValueError(f"Missing human label IDs: {missing}")
    queries = [q for q in queries if q.get("relevant_chunk_ids")]
    path = Path(args.output)
    records = []
    context_records = []
    for variant in ("baseline", "contextual_header"):
        cfg = dict(contextual_header=variant == "contextual_header", parent_window=False, parent_neighbors=1, parent_max_chars=2400)
        search.context_settings = lambda cfg=cfg: cfg
        context.settings = lambda cfg=cfg: cfg
        for name, params in MODE_SPECS:
            for q in queries:
                start = perf_counter()
                error = None
                try:
                    rows = search.search(q["query"], limit=10, **mode_parameters(q["query"], params))
                except Exception as exc:
                    rows = []
                    error = type(exc).__name__
                elapsed = (perf_counter() - start) * 1000
                ranked = [r["chunk_id"] for r in rows]
                record = dict(
                    track="prose",
                    source="gold",
                    query_id=hashlib.sha256(q["query"].encode()).hexdigest()[:20],
                    query=q["query"],
                    city=q.get("city") or RuleBasedQueryRewriter().extract_metadata(q["query"]).get("city") or "unspecified",
                    category=q.get("category") or "unspecified",
                    query_type=q.get("query_type") or "unreviewed",
                    mode=name if variant == "baseline" else f"{name}:contextual_header",
                    ranked_ids=ranked,
                    metrics=evaluate_query(q["relevant_chunk_ids"], ranked),
                    diversity=diversity([dict(r, embedding=existing.get(r["chunk_id"])) for r in rows]),
                    latency_ms=elapsed,
                    error=error,
                )
                records.append(record)
                cfg["parent_window"] = True
                expanded = context.expand_parents(rows)
                cfg["parent_window"] = False
                context_records.append(
                    dict(
                        query_id=record["query_id"],
                        mode=record["mode"],
                        source="gold",
                        track="prose",
                        child_order_unchanged=[r["chunk_id"] for r in expanded] == ranked,
                        child_citations_preserved=all(r["citation_chunk_id"] == r["chunk_id"] for r in expanded),
                        context_characters=[len(r["parent_text"]) for r in expanded],
                        added_characters=[max(0, len(r["parent_text"]) - len(r["text"])) for r in expanded],
                    )
                )
            print(f"prose, gold (n={len(queries)}): {name}, {variant}", flush=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    path.with_name("prose-parent-context.json").write_text(json.dumps(context_records, indent=2) + "\n")


if __name__ == "__main__":
    main()
