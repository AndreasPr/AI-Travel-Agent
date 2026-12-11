"""Synthetic offline validity checks; no live model, database or human labels."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from backend.places.fts import fts_input, build_fts_query
from eval.retrieval import places_v2 as adapter
from eval.retrieval.silver import generate, query_problem, compatible
from eval.retrieval.label_queue import blind_pool, write_queue


def synthetic_rows():
    return [dict(id=str(i), city='Lisbon', category='see', name=f'Synthetic Museum {i}',
                 neighborhood_effective='Synthetic District', description='Synthetic art exhibit',
                 lat=1, lon=1, interest_tags=['museum'], coord_quality='listed', flags=[], embedding=[1., 0.]) for i in range(3)]


def test_silver_queries_have_no_empty_slots_or_repeated_words():
    queries = generate(synthetic_rows(), minimum=1)
    assert queries and all(query_problem(q['query']) is None for q in queries)
    assert all(len(q['relevant_ids']) >= 2 for q in queries)
    for text in ('Find  museums', 'Find {tag} sights', 'activity activities in Lisbon'):
        assert query_problem(text)


def test_incompatible_category_tag_pairs_are_rejected():
    assert not compatible('eat', ['nature'])
    assert not compatible('buy', ['drinks'])
    assert compatible('eat', ['food'])
    rows = synthetic_rows()
    rows[0].update(category='eat', interest_tags=['nature'])
    assert not any(q['target_id'] == '0' for q in generate(rows, minimum=1))


class SyntheticConnection:
    def execute(self, statement):
        sql = str(statement.compile(dialect=postgresql.dialect()))
        rows = synthetic_rows()
        rows = [rows[2]] if '@@' in sql else rows
        return SimpleNamespace(mappings=lambda: rows)


def query():
    return dict(city='Lisbon', query='museum art', tags=['museum'])


def test_eval_uses_production_fts_builder(monkeypatch):
    from backend.places import search
    assert adapter.build_fts_query is search.build_fts_query
    called = []
    def builder(*args, **kwargs):
        called.append((args, kwargs))
        return build_fts_query(*args, **kwargs)
    monkeypatch.setattr(adapter, 'build_fts_query', builder)
    adapter.retrieve(query(), adapter.configurations()['fts(or_terms)'], SyntheticConnection())
    assert called[0][1] == {'query_text': 'museum art', 'mode': 'or_terms'}


def test_fts_or_terms_retains_remaining_terms():
    # Two disjoint lexemes: PostgreSQL AND needs both, OR needs either.
    words = {'museum'}
    raw = fts_input('Lisbon', query_text='museum garden')
    expanded = fts_input('Lisbon', query_text='museum garden', mode='or_terms')
    assert not set(raw.split()) <= words
    assert any(term in words for term in expanded.split(' OR '))
    assert expanded == 'museum OR garden'


def test_default_fts_mode_unchanged():
    from sqlalchemy import func
    raw = 'Find museums in Lisbon'
    old = func.websearch_to_tsquery('simple', raw)
    new = build_fts_query('Lisbon', query_text=raw)
    assert str(old.compile()) == str(new.compile())
    assert old.compile().params == new.compile().params
    assert fts_input('Lisbon', ['museum']) == 'museo OR museu OR museum OR musée'


def test_empty_fts_rate_reported():
    from eval.retrieval.report_v2 import mode_health
    value = mode_health([{'mode_health': {'fts_empty': True}}, {'mode_health': {'fts_empty': False}}])
    assert value['empty_fts_rate'] == .5 and value['empty_fts_rate_n'] == 2
    assert mode_health([{}])['empty_fts_rate'] is None
    from eval.retrieval.report_v2 import summarize, render
    rows = [dict(track='places', source='silver', mode='fts', query_id=str(i),
                 metrics={'ndcg@10': 0.}, latency_ms=1.,
                 diversity={'neighborhoods': 0, 'categories': 0, 'mean_pairwise_similarity': None},
                 mode_health={'fts_empty': empty}) for i, empty in enumerate([True, False])]
    table = render(summarize(rows))
    assert 'empty_fts_rate' in table and '0.500' in table
    assert 'Neighborhoods@10' in table and 'Mean pairwise similarity' in table


def install_synthetic_models(monkeypatch):
    monkeypatch.setattr(adapter, 'comparison_embedder', lambda *a: SimpleNamespace(encode_query=lambda q: [1., 0.]))
    monkeypatch.setattr(adapter, 'reranker', lambda: SimpleNamespace(
        rerank=lambda rows, query, limit: [dict(r, rerank_score=1.) for r in rows[:limit]]))


def test_hybrid_differs_from_vector_when_fts_nonempty(monkeypatch):
    install_synthetic_models(monkeypatch)
    health = {}
    rows = adapter.retrieve(query(), adapter.configurations()['hybrid(or_terms)'], SyntheticConnection(), diagnostics=health)
    assert rows[0]['id'] == '2'
    assert health['hybrid_differs_from_vector'] is True and health['fts_empty'] is False


def test_rerank_input_text_logged(monkeypatch):
    install_synthetic_models(monkeypatch)
    health = {}
    adapter.retrieve(query(), adapter.configurations()['hybrid+rerank(header_text)'], SyntheticConnection(), diagnostics=health)
    assert health['rerank_inputs'][0]['text'].startswith('Lisbon > Synthetic District > see: Synthetic Museum')


def test_label_queue_hides_mode_names():
    rows = blind_pool({'query': 'Synthetic art', 'type': 'vague_intent'}, [synthetic_rows(), synthetic_rows()])
    assert len(rows) == 3
    assert not any(key in row for row in rows for key in ('mode', 'found_by', 'rank', 'score', 'best_rank'))


def test_label_queue_never_prefills_relevance(tmp_path):
    rows = blind_pool({'query': 'Synthetic art', 'type': 'vague_intent'}, [synthetic_rows()])
    assert all(r['relevant'] == '' for r in rows)
    path = tmp_path/'synthetic.csv'
    path.write_text('query,relevant\nsynthetic,1\n')
    with pytest.raises(ValueError, match='human labels'):
        write_queue(path, rows, list(rows[0]))


def test_gold_gate_still_refuses_without_approval(tmp_path, monkeypatch):
    from eval.retrieval.gold_gate import main
    path = tmp_path/'review.json'
    path.write_text(json.dumps({'status': 'pending M18 review'}))
    monkeypatch.setattr('sys.argv', ['gold_gate', 'select', '--review', str(path), '--records', 'absent'])
    with pytest.raises(ValueError, match='not approved'):
        main()
    assert json.loads(Path('eval/retrieval/gold-v2-review.json').read_text())['status'] != 'approved M18'


def test_synthetic_downstream_mmr_toggle_is_real(monkeypatch):
    install_synthetic_models(monkeypatch)
    calls = []
    def choose(rows, limit, **kwargs):
        calls.append(True)
        return rows[:limit]
    monkeypatch.setattr(adapter, 'mmr', choose)
    adapter.retrieve(query(), adapter.configurations()['hybrid+rerank'], SyntheticConnection())
    assert not calls
    adapter.retrieve(query(), adapter.configurations()['hybrid+rerank+MMR'], SyntheticConnection())
    assert calls == [True]
