"""Synthetic literal text exercises the actual PostgreSQL full-text operators."""
import pytest
from sqlalchemy import select, func
from backend.db.connect import engine
from backend.places.fts import build_fts_query


@pytest.mark.integration
def test_fts_or_terms_matches_when_and_does_not():
    with engine.connect() as conn:
        document = func.to_tsvector('simple', 'synthetic museum')
        query = 'museum garden'
        assert conn.execute(select(document.op('@@')(build_fts_query('Lisbon', query_text=query)))).scalar_one() is False
        assert conn.execute(select(document.op('@@')(build_fts_query('Lisbon', query_text=query, mode='or_terms')))).scalar_one() is True
