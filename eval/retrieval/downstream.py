"""Explicit Ollama-only pipeline experiment with fixed prompts and one seed."""

import argparse
import asyncio
import importlib
import json
from pathlib import Path
from statistics import mean
from time import perf_counter
from backend.agent.loop import Agent
from backend.agent.models import ChatRequest
from backend.agent.providers import provider_for
from backend.agent.store import PostgresTripStore
from backend.llm.config import load_config
from eval.retrieval.places_v2 import configurations, retrieve

MODES = {"fts_only": "fts", "hybrid": "hybrid", "hybrid+rerank": "hybrid+rerank", "hybrid+rerank+MMR": "hybrid+rerank+MMR"}


def plan_metrics(result):
    payload = result.model_dump(mode="json")
    traces = payload["tool_trace"]
    places = {
        p["place_id"]: p
        for t in traces
        if t.get("tool") == "search_places" and t.get("status") == "ok"
        for p in (t.get("data") or {}).get("places", [])
    }
    items = [i for d in (payload.get("itinerary") or {}).get("days", []) for i in d["items"]]
    used = [places[i["place_id"]] for i in items if i.get("place_id") in places]
    tags = {tag for p in used for tag in p["interest_tags"]}
    best = [t["data"] for t in traces if t.get("tool") == "plan_pipeline" and t.get("data", {}).get("stage") == "verified"]
    best = min(best, key=lambda t: t.get("error_count", 10**6)) if best else None
    return dict(
        plan_error=not bool(payload.get("itinerary")) or any(i.get("severity") == "error" for i in payload["issues"]),
        issues=[i.get("name") for i in payload["issues"] if i.get("severity") == "error"],
        distinct_neighborhoods=len({p["neighborhood"] for p in used if p.get("neighborhood")}),
        interest_coverage=len(tags & {"museum", "food"}) / 2,
        mean_daily_travel_minutes=mean(d["travel_minutes"] for d in best["days"]) if best and best["days"] else None,
        selection_fallback=(best["selection_source"] == "fallback") if best else None,
    )


async def run(args):
    search = importlib.import_module("backend.places.search")
    original = search.search_places
    configs = configurations()
    # Initialize local model libraries before entering the tool worker threads.
    from backend.places.variants import model_spec

    spec = model_spec(configs["hybrid"]["settings"]["embedding_model"])
    search.comparison_embedder(spec["model"], spec.get("revision")).encode_query("Lisbon museums")
    search.reranker().rerank([{"id": "warmup", "text": "Lisbon museums"}], "Lisbon", limit=1)
    cfg = load_config()
    for spec in cfg["providers"]["ollama"]["models"].values():
        spec.setdefault("generation_options", {})["seed"] = 42
    prompts = json.loads(Path("eval/retrieval/downstream-prompts.json").read_text())
    path = Path(args.output)
    completed = (
        {(r["mode"], r["prompt_id"]) for r in (json.loads(line) for line in path.read_text().splitlines())} if path.exists() else set()
    )
    try:
        for mode, adapter in MODES.items():

            def selected(request, ctx, adapter=adapter, mode=mode):
                query = dict(
                    query=" ".join([request.city, *request.interests]),
                    city=request.city,
                    tags=request.interests,
                    categories=request.categories,
                    neighborhood=request.neighborhood,
                )
                with ctx.runtime.session_factory() as session:
                    rows = retrieve(query, configs[adapter], session, limit=request.max_results)
                envelope_mode = "hybrid+rerank" if "rerank" in mode else mode
                return [search.present(r, envelope_mode) for r in rows if search.eligible(r, request)]

            search.search_places = selected
            for prompt in prompts:
                if (mode, prompt["id"]) in completed:
                    continue
                agent = Agent(store=PostgresTripStore(), config=cfg, providers=lambda role: provider_for(role, cfg, "ollama"))
                start = perf_counter()
                try:
                    result = await agent.chat(ChatRequest(message=prompt["message"]))
                    record = dict(prompt_id=prompt["id"], mode=mode, seed=42, provider="ollama", **plan_metrics(result))
                    record["models"] = sorted({call["model"] for call in result.usage.calls})
                finally:
                    agent.runtime.close()
                record["latency_seconds"] = perf_counter() - start
                with path.open("a") as handle:
                    handle.write(json.dumps(record) + "\n")
                print(json.dumps(record), flush=True)
    finally:
        search.search_places = original


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="eval/results/downstream-retrieval.jsonl")
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
