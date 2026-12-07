"""Synthetic offline variant checks; no model downloads or network calls."""
from copy import deepcopy
from types import SimpleNamespace

from sqlalchemy import select, func
from sqlalchemy.dialects import postgresql

from backend.places import search as places_search
from backend.places.variants import passage, storage_column, model_spec, QueryBuilder
from backend.places.experiments import expand, STAGES
from backend.places.profile import summarize, table
from backend.places.storage import places
from backend.rag.context import embedding_text, parent_window
from backend.rag.config import CONFIG_DIR, read_yaml
from backend.tools.models import PlacesInput
from test_search_places import synthetic_row


def test_embedding_variants_use_separate_columns():
    from backend.places.reembed import reembed
    row = synthetic_row()
    writes = []
    class Connection:
        def execute(self, statement):
            if statement.is_select:
                return SimpleNamespace(mappings=lambda: [row])
            writes.append(statement)
    encoder = SimpleNamespace(encode=lambda texts: [[0.0]*384 for _ in texts])
    for variant in ['v2_no_meta', 'v3_tags']:
        result = reembed(Connection(), encoder, 'bge_small', variant)
        assert result['rows'] == 1
    assert [s.table.name for s in writes] == ['places_embeddings_bge_small']*2
    assert 'embedding_v2' in str(writes[0]) and 'embedding_v3' in str(writes[1])
    assert storage_column('bge_small', 'v1') is places.c.embedding
    assert storage_column('bge_base', 'v2_no_meta').type.dim == 768
    assert storage_column('e5_small', 'v2_no_meta').table is not storage_column('minilm', 'v2_no_meta').table


def test_v2_text_has_no_hours_or_price():
    row = synthetic_row()
    row.update(hours_text='Daily 09:00-17:00', price_raw='EUR 99', alt_name='Synthetic alternate')
    text = passage(row, 'v2_no_meta')
    assert '09:00' not in text and 'EUR 99' not in text and 'Hours:' not in text and 'Price:' not in text
    assert row['name'] in text and row['alt_name'] in text and row['description'] in text
    assert '09:00' in passage(row, 'v1')
    row['interest_tags'] = ['museum']
    assert 'museum' in passage(row, 'v3_tags')


def test_query_prefix_is_configurable_per_model():
    settings = read_yaml(CONFIG_DIR / 'places.yaml')['search']
    e5 = model_spec('e5_small')
    assert QueryBuilder('raw', settings, e5).build('synthetic query') == 'query: synthetic query'
    assert e5['passage_prefix'] == 'passage: '
    changed = {**settings, 'instruction_prefix': 'Synthetic instruction: '}
    assert QueryBuilder('bge_instruction', changed, {'query_prefix': ''}).build('q') == 'Synthetic instruction: q'
    assert 'Lisbon' in QueryBuilder('interest_template', settings, {'query_prefix': ''}).build('', city='Lisbon', interests=['museum'])


def test_multi_query_cached_and_bounded_to_three(tmp_path):
    settings = dict(enabled=True, model='synthetic-local', version='synthetic-v1', max_paraphrases=20, cache_dir=str(tmp_path))
    calls = []
    def generate(q):
        calls.append(q)
        return [f'Synthetic paraphrase {i}' for i in range(10)]
    first = expand('synthetic query', settings, generate)
    assert len(first) == 3
    assert expand('synthetic query', settings, generate) == first and calls == ['synthetic query']
    expand('synthetic query', {**settings, 'version': 'synthetic-v2'}, generate)
    assert len(calls) == 2
    assert expand('synthetic query', {**settings, 'enabled': False}, generate) == []


def test_default_behavior_unchanged_when_flags_off(monkeypatch):
    request = PlacesInput(city='Lisbon', interests=['museum'], max_results=2)
    settings = read_yaml(CONFIG_DIR / 'places.yaml')['search']
    assert settings['embedding_variant'] == 'v1' and settings['query_variant'] == 'raw'
    assert not settings['multi_query']['enabled'] and not settings['query_cache'] and not settings['rerank_cache']
    statements = []
    rows = [synthetic_row('a'), synthetic_row('b')]
    class Session:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, stmt):
            statements.append(stmt)
            return SimpleNamespace(mappings=lambda: deepcopy(rows))
    ctx = SimpleNamespace(runtime=SimpleNamespace(session_factory=Session), remaining=lambda:120, check=lambda:None)
    places_search.fetch_candidates(request, ctx, [1.,0.],80)
    actual = str(statements[-1].compile(dialect=postgresql.dialect()))
    filters = [places.c.city == request.city, places.c.category.in_(request.categories),
               places.c.category.in_(['see','do','eat','drink','buy']), ~func.coalesce(places.c.flags.any('out_of_area'),False),
               places.c.coord_quality != 'none', places.c.lat.is_not(None),places.c.lon.is_not(None)]
    legacy = select(places).where(*filters).where(places.c.embedding.is_not(None)).order_by(places.c.embedding.cosine_distance([1.,0.]),places.c.id).limit(80)
    assert actual == str(legacy.compile(dialect=postgresql.dialect()))
    monkeypatch.setattr(places_search, 'lightweight_demo', lambda:False)
    monkeypatch.setattr(places_search, 'embedder', lambda:SimpleNamespace(encode_query=lambda q:[1.,0.]))
    monkeypatch.setattr(places_search, 'reranker', lambda:SimpleNamespace(rerank=lambda candidates,q,limit:[dict(r,rerank_score=1) for r in candidates]))
    result = places_search.search_places(request,ctx)
    assert [r['place_id'] for r in result] == ['a','b']


def test_mmr_lambda_changes_diversity_on_toy_set():
    a,b,c = [synthetic_row(k,neighborhood=None) for k in 'abc']
    a['score'],b['score'],c['score'] = 1,.9,.5
    c['embedding'] = [0.,1.]
    high = places_search.mmr([a,b,c],2,weight=.9,category_penalty=0,neighborhood_penalty=0)
    low = places_search.mmr([a,b,c],2,weight=.5,category_penalty=0,neighborhood_penalty=0)
    assert [r['id'] for r in high] == ['a','b']
    assert [r['id'] for r in low] == ['a','c']


def test_parent_window_is_bounded_and_cites_child():
    child=dict(document_id=1,chunk_index=2,chunk_id='synthetic-child',text='Synthetic child')
    siblings=[dict(document_id=1,chunk_index=i,text=f'Synthetic neighbor {i}') for i in range(5)]
    result=parent_window(child,siblings,neighbors=1,max_chars=35)
    assert len(result['parent_text']) <= 35 and 'neighbor 0' not in result['parent_text']
    assert result['chunk_id'] == result['citation_chunk_id'] == 'synthetic-child'
    assert result['text'] == child['text']


def test_contextual_header_is_embedded_but_not_displayed():
    chunk=dict(city='Synthetic City',heading='See',text='Synthetic description')
    assert embedding_text(chunk,True) == 'Synthetic City > See\nSynthetic description'
    assert embedding_text(chunk,False) == chunk['text'] == 'Synthetic description'


def test_profile_script_reports_all_stages():
    samples={phase:[dict.fromkeys(STAGES,float(i)) for i in range(20)] for phase in ['cold','warm']}
    report={'latency':summarize(samples)}
    text=table(report)
    for phase in samples:
        assert set(report['latency'][phase]) == set(STAGES)
        for stage in STAGES:
            assert f'| {phase} | {stage} | 20 |' in text
            assert report['latency'][phase][stage]['p50_ms'] == 9.5


def test_e5_prefix_applied_to_reembedded_passages():
    from backend.places.reembed import reembed
    texts = []
    class Connection:
        def execute(self, statement):
            return SimpleNamespace(mappings=lambda: [synthetic_row()])
    def encode(values):
        texts.extend(values)
        return [[0.0]*384 for _ in values]
    reembed(Connection(), SimpleNamespace(encode=encode), 'e5_small', 'v2_no_meta')
    assert len(texts) == 1 and texts[0].startswith(model_spec('e5_small')['passage_prefix'])
    assert texts[0].startswith('passage: ')


def test_contextual_reembed_only_updates_separate_column():
    from backend.rag.reembed_context import reembed_context
    inputs, writes = [], []
    row=dict(id=1,city='Synthetic City',topic='see',text='Synthetic child.',document_text='== Museums ==\nSynthetic child.')
    class Connection:
        def execute(self, stmt):
            if stmt.is_select:
                return SimpleNamespace(mappings=lambda:[row])
            writes.append(stmt)
    def encode(texts):
        inputs.extend(texts)
        return [[0.0]*384 for _ in texts]
    report=reembed_context(Connection(),SimpleNamespace(encode=encode))
    assert inputs == ['Synthetic City > Museums\nSynthetic child.']
    assert report['header_sources'] == {'stored_heading':1}
    assert len(writes)==1
    assert 'SET embedding_context=' in str(writes[0])
    assert 'SET text=' not in str(writes[0]) and 'SET embedding=' not in str(writes[0])


def test_parent_window_does_not_cross_section():
    child=dict(document_id=1,chunk_index=2,chunk_id='synthetic-child',text='Synthetic child',section='See')
    siblings=[dict(document_id=1,chunk_index=1,text='Synthetic other section',section='Eat'),child]
    assert parent_window(child,siblings)['parent_text'] == child['text']


def test_weighted_rrf_and_lru_flags_are_effective():
    from backend.rag.retrieval.hybrid import reciprocal_rank_fusion
    from backend.places.experiments import CACHE, cached
    assert reciprocal_rank_fusion(['a','b'],['b','a'],k=60,weights=[1,2])[0][0]=='b'
    assert reciprocal_rank_fusion(['a','b'],['b','a'],k=60,weights=[2,1])[0][0]=='a'
    CACHE.clear()
    calls=[]
    def compute():
        calls.append(1)
        return 'synthetic result'
    for _ in range(2):
        assert cached(('synthetic','q'),compute,enabled=True,size=1)=='synthetic result'
    assert len(calls)==1
    cached(('synthetic','q2'),compute,enabled=True,size=1)
    cached(('synthetic','q'),compute,enabled=True,size=1)
    assert len(calls)==3
    cached(('synthetic','q'),compute,enabled=False)
    assert len(calls)==4
    CACHE.clear()
