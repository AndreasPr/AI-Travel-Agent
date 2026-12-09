"""Synthetic harness tests; no live retrieval or model calls."""

import pytest
from eval.retrieval.silver import generate, contains_name
from eval.retrieval.statistics import paired_difference, split_ids, diversity, source_groups


def test_silver_queries_do_not_contain_target_name_unless_counted():
    rows = [
        dict(
            id=str(i),
            name=f"Synthetic Place {i}",
            city="Lisbon",
            category="see",
            lat=38.7,
            lon=-9.1,
            neighborhood_effective=f"District {i}",
            interest_tags=["art"],
        )
        for i in range(80)
    ]
    queries = generate(rows)
    assert len(queries) >= 300
    assert all(q["source"] == "silver" for q in queries)
    assert all(contains_name(q["query"], q["target_name"]) == q["contains_target_name"] for q in queries)
    assert not any(q["contains_target_name"] for q in queries)
    assert all(q["target_id"] in q["relevant_ids"] for q in queries)


def test_bootstrap_difference_interval_known_values():
    result = paired_difference({"a": 1.0, "b": 1.0}, {"a": 0.5, "b": 0.5})
    assert result["low"] == result["high"] == result["mean"] == 0.5
    assert result["supported"]
    zero = paired_difference({"a": 1.0, "b": 0.0}, {"a": 1.0, "b": 0.0})
    assert zero["low"] == zero["high"] == 0
    assert not zero["supported"]
    with pytest.raises(ValueError):
        paired_difference({"a": 1.0}, {"b": 1.0})


def test_gold_and_silver_never_mixed_in_report():
    records = [dict(track="places", source="gold", score=0), dict(track="places", source="silver", score=1)]
    grouped = source_groups(records)
    assert grouped[("places", "gold")] == [records[0]]
    assert grouped[("places", "silver")] == [records[1]]
    with pytest.raises(ValueError):
        source_groups([dict(track="places", score=1)])


def test_split_is_stable_for_seed():
    ids = [str(i) for i in range(70)]
    dev, test = split_ids(ids)
    assert (dev, test) == split_ids(list(reversed(ids)))
    assert not set(dev) & set(test)
    assert set(dev) | set(test) == set(ids)
    assert len(dev) == len(test) == 35


def test_diversity_metric_known_values():
    rows = [
        dict(neighborhood_effective="A", category="see", embedding=[1, 0]),
        dict(neighborhood_effective="B", category="eat", embedding=[0, 1]),
        dict(neighborhood_effective=None, category="see", embedding=[1, 0]),
    ]
    value = diversity(rows)
    assert value["neighborhoods"] == 2
    assert value["categories"] == 2
    assert value["mean_pairwise_similarity"] == pytest.approx(1 / 3)
    assert value["similarity_pairs"] == 3


def test_report_keeps_source_sample_sizes_and_paired_intervals():
    from eval.retrieval.report_v2 import summarize, render

    records = []
    for source, score in [("gold", 0.0), ("silver", 1.0)]:
        for mode in ("vector", "hybrid"):
            records.append(
                dict(
                    track="places",
                    source=source,
                    mode=mode,
                    query_id="synthetic",
                    city="Lisbon",
                    category="see",
                    query_type="synthetic",
                    latency_ms=1.0,
                    metrics={"ndcg@10": score},
                    diversity={"neighborhoods": 1, "categories": 1, "mean_pairwise_similarity": None},
                )
            )
    report = summarize(records)
    assert len(report) == 4
    assert all(row["n"] == 1 for row in report)
    assert all(row["metrics"]["ndcg@10"]["mean"] == (0 if row["source"] == "gold" else 1) for row in report)
    assert "| gold |" in render(report) and "| silver |" in render(report)
    assert all(not row["paired_ndcg_difference"]["supported"] for row in report if row["mode"] == "hybrid")


def test_comparison_design_is_not_a_full_grid():
    from eval.retrieval.places_v2 import configurations

    configs = configurations()
    assert len([k for k in configs if k.startswith("text:")]) == 9
    assert len([k for k in configs if k.startswith("model:")]) == 4
    for name, value in configs.items():
        if name.startswith("text:"):
            assert value["settings"]["embedding_model"] == "bge_small"
        if name.startswith("model:"):
            assert value["settings"]["embedding_variant"] == "v2_no_meta"


def test_synthetic_downstream_metrics_do_not_hide_missing_plans():
    from types import SimpleNamespace
    from eval.retrieval.downstream import plan_metrics

    missing = SimpleNamespace(model_dump=lambda **kw: dict(itinerary=None, tool_trace=[], issues=[]))
    result = plan_metrics(missing)
    assert result["plan_error"]
    assert result["mean_daily_travel_minutes"] is None
    assert result["selection_fallback"] is None
    assert result["interest_coverage"] == 0


def test_gold_ids_reject_cosmetic_split_leakage():
    from eval.retrieval.prepare_gold_v2 import query_id

    assert query_id("  Museums in Lisbon ") == query_id("museums  IN lisbon")


def test_synthetic_silver_matching_neighborhood_requires_all_tags():
    rows = [
        dict(
            id="a",
            name="Synthetic A",
            city="Lisbon",
            category="see",
            lat=1,
            lon=1,
            neighborhood_effective="District",
            interest_tags=["museum", "art"],
        ),
        dict(
            id="b",
            name="Synthetic B",
            city="Lisbon",
            category="see",
            lat=1,
            lon=1,
            neighborhood_effective="District",
            interest_tags=["museum"],
        ),
        dict(
            id="c",
            name="Synthetic C",
            city="Lisbon",
            category="see",
            lat=1,
            lon=1,
            neighborhood_effective="District",
            interest_tags=["museum", "art"],
        ),
    ]
    rows = generate(rows, minimum=1)
    both = next(q for q in rows if q["target_id"] == "a" and set(q["tags"]) == {"museum", "art"})
    assert both["relevant_ids"] == ["a", "c"]


def test_synthetic_downstream_report_preserves_missing_denominators():
    from eval.retrieval.downstream_report import summarize

    row = dict(
        mode="fts_only",
        prompt_id="synthetic",
        plan_error=True,
        distinct_neighborhoods=0,
        interest_coverage=0,
        mean_daily_travel_minutes=None,
        selection_fallback=None,
    )
    result = summarize([row])
    assert result[0]["status"] == "incomplete"
    assert result[0]["plan_error_rate"] == 1
    assert result[0]["travel_n"] == result[0]["selection_n"] == 0
    assert result[0]["mean_daily_travel_minutes"] is None
    assert all(r["status"] == "not run" for r in result[1:])


def test_report_readme_supports_separate_v2_sources(tmp_path):
    import json
    from eval.retrieval.readme import update_readme
    from eval.retrieval.report_v2 import summarize

    records = [
        dict(
            track="places",
            source=source,
            mode="vector",
            query_id="synthetic",
            metrics={"ndcg@10": value},
            diversity=dict(neighborhoods=1, categories=1, mean_pairwise_similarity=None),
            latency_ms=1,
        )
        for source, value in [("gold", 0), ("silver", 1)]
    ]
    data = tmp_path / "results.json"
    data.write_text(json.dumps(summarize(records)))
    readme = tmp_path / "README.md"
    readme.write_text("before\n<!-- RETRIEVAL:START -->\nold\n<!-- RETRIEVAL:END -->\nafter")
    update_readme(readme, data)
    assert "| gold |" in readme.read_text() and "| silver |" in readme.read_text()
    assert readme.read_text().startswith("before") and readme.read_text().endswith("after")


def test_gold_selection_rejects_test_and_silver_leakage():
    from eval.retrieval.gold_gate import select_dev, compare_test

    rows = [
        dict(source="gold", track="places", query_id="dev", mode=mode, metrics={"ndcg@10": score})
        for mode, score in [("vector", 0.5), ("hybrid", 1.0)]
    ]
    assert select_dev(rows, {"dev"}) == "hybrid"
    with pytest.raises(ValueError):
        select_dev(rows, {"test"})
    with pytest.raises(ValueError):
        select_dev([{**r, "source": "silver"} for r in rows], {"dev"})
    with pytest.raises(ValueError):
        compare_test(rows, {"test"}, "hybrid")
    result = compare_test([{**r, "query_id": "test"} for r in rows], {"test"}, "hybrid")
    assert result["low"] == result["high"] == 0.5


def test_embedding_instruction_never_enters_lexical_query(monkeypatch):
    from eval.retrieval import places_v2 as adapter

    settings = adapter.configurations()["text:v1:bge_instruction"]["settings"]
    monkeypatch.setattr(adapter, "expand", lambda *args: ["art galleries"])
    vectors, lexical = adapter.query_texts(
        dict(query="museums", city="Lisbon", tags=["museum"]), settings, {"query_prefix": "query: "}, True
    )
    assert lexical == ["museums", "art galleries"]
    assert all(v.startswith("query: Represent this sentence") for v in vectors)
