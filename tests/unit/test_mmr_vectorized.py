"""Synthetic property cases compare against the original scalar implementation."""

import random
from backend.places.search import cosine, mmr


def reference_mmr(candidates, limit, *, weight=0.7, neighborhood_penalty=0.1, category_penalty=0.1):
    """Min-max relevance; max pairwise cosine plus soft metadata redundancy."""
    remaining = {row["id"]: row for row in candidates}
    if not remaining:
        return []
    scores = [float(row["score"]) for row in remaining.values()]
    low, high = min(scores), max(scores)

    def relevance(row):
        return (float(row["score"]) - low) / (high - low) if high > low else 1.0

    selected = []

    def utility(row):
        redundancy = max(
            (
                cosine(row.get("embedding"), other.get("embedding"))
                + (
                    neighborhood_penalty
                    if row.get("neighborhood_effective") is not None
                    and row["neighborhood_effective"] == other.get("neighborhood_effective")
                    else 0
                )
                + (category_penalty if row["category"] == other["category"] else 0)
                for other in selected
            ),
            default=0.0,
        )
        return weight * relevance(row) - (1 - weight) * redundancy

    while remaining and len(selected) < limit:
        chosen = min(remaining.values(), key=lambda row: (-utility(row), row["id"]))
        selected.append(chosen)
        remaining.pop(chosen["id"])
    return selected


def test_vectorized_mmr_matches_reference_on_200_random_sets():
    rng = random.Random(42)
    for _ in range(200):
        rows = []
        for i in range(rng.randint(1, 80)):
            vector = [rng.uniform(-1, 1) for _ in range(12)]
            if rng.random() < 0.1:
                vector = None
            elif rng.random() < 0.1:
                vector = [0.0] * 12
            rows.append(
                dict(
                    id=f"{i:03}",
                    score=rng.choice([0.0, 1.0, rng.random()]),
                    embedding=vector,
                    category=rng.choice(["see", "eat", "buy"]),
                    neighborhood_effective=rng.choice([None, "A", "B"]),
                )
            )
        options = dict(
            weight=rng.choice([0.0, 0.5, 0.7, 0.9, 1.0]),
            neighborhood_penalty=rng.choice([0, 0.1, 0.2]),
            category_penalty=rng.choice([0, 0.1, 0.2]),
        )
        count = rng.randint(0, 40)
        expected = reference_mmr(rows, count, **options)
        assert [r["id"] for r in mmr(rows, count, **options)] == [r["id"] for r in expected]


def test_synthetic_tool_spans_keep_parent_across_thread_pool():
    import asyncio
    from types import SimpleNamespace
    from pydantic import BaseModel
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from backend.observability import telemetry as t
    from backend.tools.runtime import ToolRuntime, ToolDefinition, Policy

    class Synthetic(BaseModel):
        value: str = "synthetic"

    old = (t._provider, t._registry, t._metrics)
    exporter = InMemorySpanExporter()
    t.configure(exporter)
    store = SimpleNamespace(save_result=lambda result: None)
    definition = ToolDefinition(
        "synthetic", "synthetic pipeline test", Synthetic, Synthetic, lambda request, ctx: request, "synthetic", Policy()
    )
    runtime = ToolRuntime(definitions={"synthetic": definition}, store=store, session_factory=lambda: None)

    async def run():
        with t.span("synthetic.parent"):
            result = await runtime.aexecute("synthetic", {})
            assert result.status == "ok"

    try:
        asyncio.run(run())
        spans = {s.name: s for s in exporter.get_finished_spans()}
        for name in ("tool.runtime.handler", "tool.runtime.output_validation", "tool.runtime.serialization", "tool.runtime.evidence_write"):
            assert spans[name].parent.span_id == spans["synthetic.parent"].context.span_id
    finally:
        runtime.close()
        t._provider.shutdown()
        t._provider, t._registry, t._metrics = old
