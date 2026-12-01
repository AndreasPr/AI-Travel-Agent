"""Synthetic Postgres upserts; no HTTP or embedding model calls."""
import importlib.util
from uuid import uuid4

import pytest
from sqlalchemy import text
from alembic.migration import MigrationContext
from alembic.operations import Operations


@pytest.mark.integration
def test_ingest_is_idempotent():
    from backend.db.connect import engine
    from backend.places.ingest import ingest
    from backend.rag.config import read_yaml
    schema = 'synthetic_places_' + uuid4().hex
    spec = importlib.util.spec_from_file_location('places_migration', 'backend/alembic/versions/20261201_places.py')
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    class Client:
        def pages(self, city):
            return [dict(title=city, text='{{see|name=Synthetic Museum|content=}}', revision_id='synthetic',
                         url='https://example.invalid/synthetic', retrieved_at='2026-12-01T00:00:00+00:00')]
        def bounds(self, *args):
            return (38, 39, -10, -8)
        def wikidata(self, ids):
            return {}
        def geocode(self, query):
            return []
    class Embedder:
        def encode(self, texts):
            return [[0.1] * 384 for _ in texts]
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        try:
            connection.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
            for _ in range(2):
                report = ingest('Lisbon', Client(), Embedder(), connection, read_yaml('config/places.yaml'), read_yaml('config/place_tags.yaml'))
                assert report['places_kept'] == 1
            assert connection.scalar(text('SELECT count(*) FROM places')) == 1
            assert connection.scalar(text("SELECT count(*) FROM places WHERE search_text @@ plainto_tsquery('simple', 'Museum')")) == 1
        finally:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
