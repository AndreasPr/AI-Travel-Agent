"""Synthetic places search in an isolated Postgres schema; no models or HTTP."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from backend.db.connect import engine
from backend.db.models import StoredToolResult, ToolHTTPCache
from backend.places.parser import parse_page
from backend.places.storage import metadata, upsert
from backend.rag.config import read_yaml
from backend.tools.runtime import ToolRuntime
from backend.tools.storage import PostgresStore


@pytest.mark.integration
def test_search_places_synthetic_temporary_schema(monkeypatch):
    schema = 'synthetic_places_search_' + uuid4().hex
    scoped = engine.execution_options(schema_translate_map={None: schema})
    monkeypatch.setattr('backend.places.search.lightweight_demo', lambda: False)
    vector = [1.] + [0.] * 383
    monkeypatch.setattr('backend.places.search.embedder', lambda: SimpleNamespace(encode_query=lambda q: vector))
    monkeypatch.setattr('backend.places.search.reranker', lambda: SimpleNamespace(
        rerank=lambda rows, query, limit: [dict(row, rerank_score=1.) for row in rows[:limit]]))
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        with scoped.begin() as connection:
            metadata.create_all(connection)
            StoredToolResult.__table__.create(connection)
            ToolHTTPCache.__table__.create(connection)
            rows, _ = parse_page(dict(title='Lisbon', text='\n'.join([
                '{{see|name=Synthetic Museum|lat=38.7|long=-9.1}}',
                '{{eat|name=Synthetic Cafe|lat=38.7|long=-9.1}}',
                '{{sleep|name=Synthetic Hotel|lat=38.7|long=-9.1}}',
                '{{listing|name=Synthetic Desk|lat=38.7|long=-9.1}}',
                '{{see|name=Synthetic Unlocated}}',
                '{{see|name=Synthetic Rejected|lat=38.7|long=-9.1}}',
            ]), revision_id='synthetic', url='https://example.invalid/synthetic',
                retrieved_at='2026-12-02T00:00:00+00:00'), 'Lisbon', 'Portugal', read_yaml('config/place_tags.yaml'))
            for row in rows:
                row['embedding'] = vector
                row['coord_quality'] = 'listed' if row['lat'] else 'none'
                if row['name'] == 'Synthetic Rejected':
                    row['flags'] = ['out_of_area']
            upsert(connection, rows)
        runtime = ToolRuntime(store=PostgresStore(scoped), session_factory=sessionmaker(scoped))
        try:
            result = runtime.execute('search_places', {'city': 'Lisbon'})
            assert result.status == 'ok', result.model_dump()
            assert {row.category for row in result.data.places} == {'see', 'eat'}
            assert all(row.retrieval_mode == 'hybrid+rerank' for row in result.data.places)
            saved = runtime.store.get_result(result.tool_result_id)
            assert len(saved['data']['places']) == 2
            excluded = [row.place_id for row in result.data.places]
            assert runtime.execute('search_places', {'city': 'Lisbon', 'exclude_place_ids': excluded}).status == 'no_data'
            monkeypatch.setattr('backend.places.search.lightweight_demo', lambda: True)
            fts = runtime.execute('search_places', {'city': 'Lisbon', 'categories': ['eat'], 'interests': ['food']})
            assert len(fts.data.places) == 1 and fts.data.places[0].retrieval_mode == 'fts_only'
            unlocated = runtime.execute('search_places', {'city': 'Lisbon', 'include_unlocated': True})
            assert len(unlocated.data.places) == 3
            assert any(row.coord_quality == 'none' for row in unlocated.data.places)
        finally:
            runtime.close()
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
