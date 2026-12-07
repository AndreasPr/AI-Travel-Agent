"""Separate optional places vectors; preserve the current index."""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = '20261206_retrieval_variants'
down_revision = '20261204_hotel_locations'
branch_labels = None
depends_on = None


def upgrade():
    for model, dimension in [('bge_small', 384), ('bge_base', 768), ('e5_small', 384), ('minilm', 384)]:
        op.create_table('places_embeddings_' + model,
                        sa.Column('place_id', sa.Text(), sa.ForeignKey('places.id', ondelete='CASCADE'), primary_key=True),
                        *(sa.Column('embedding_' + variant, Vector(dimension), nullable=True) for variant in ['v1', 'v2', 'v3']))


def downgrade():
    for model in ['minilm', 'e5_small', 'bge_base', 'bge_small']:
        op.drop_table('places_embeddings_' + model)
