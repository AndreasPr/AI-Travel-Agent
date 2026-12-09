"""Opt-in, separately stored embedding variants and named query builders."""
from sqlalchemy import Table, Column, Text, MetaData
from pgvector.sqlalchemy import Vector
from backend.rag.config import CONFIG_DIR, read_yaml

VARIANTS = {'v1': 'embedding_v1', 'v2_no_meta': 'embedding_v2', 'v3_tags': 'embedding_v3'}
# Migration layout is stable; model names and prefixes live in configuration.
LAYOUT = {'bge_small': 384, 'bge_base': 768, 'e5_small': 384, 'minilm': 384}
metadata = MetaData()
TABLES = {key: Table('places_embeddings_' + key, metadata, Column('place_id', Text, primary_key=True),
                     *(Column(name, Vector(dimension), nullable=True) for name in VARIANTS.values()))
          for key, dimension in LAYOUT.items()}


def model_spec(key):
    return read_yaml(CONFIG_DIR / 'models.yaml')['embeddings']['candidates'][key]


def storage_column(model, variant):
    if model == 'bge_small' and variant == 'v1':
        from backend.places.storage import places
        return places.c.embedding
    return TABLES[model].c[VARIANTS[variant]]


def passage(row, variant='v1'):
    if variant == 'v1':
        # Ingestion needs the wikitext parser; hosted FTS retrieval does not.
        from backend.places.parser import embedding_text
        return embedding_text(row)
    if variant not in VARIANTS:
        raise ValueError('Unknown embedding variant')
    text = f"{row['city']} > {row.get('neighborhood_effective') or ''}: {row['name']}"
    if row.get('alt_name'):
        text += f" ({row['alt_name']})"
    text += '. ' + (row.get('description') or '')[:600]
    if variant == 'v3_tags':
        text += '. ' + ' '.join([row['category'], *(row.get('interest_tags') or [])])
    return text


class QueryBuilder:
    def __init__(self, name, settings, model):
        if name not in {'raw', 'bge_instruction', 'interest_template'}:
            raise ValueError('Unknown query builder')
        self.name, self.settings, self.model = name, settings, model

    def build(self, raw, *, city='', interests=(), neighborhood=''):
        text = raw
        if self.name == 'bge_instruction':
            text = self.settings['instruction_prefix'] + text
        elif self.name == 'interest_template':
            text = ' '.join(self.settings['templates'][tag].format(city=city, neighborhood=neighborhood)
                            for tag in interests) or raw
        return self.model.get('query_prefix', '') + text
