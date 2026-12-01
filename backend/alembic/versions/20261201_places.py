"""Attributed structured places, local vectors and lexical indexes."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg
from pgvector.sqlalchemy import Vector

revision = '20261201_places'
down_revision = '20261118_auth'
branch_labels = None
depends_on = None


def upgrade():
    fields = ('city country neighborhood_listed neighborhood_effective category name alt_name address coord_source coord_quality '
              'hours_text hours_status price_kind price_currency price_raw price_tier url description tags_confidence wikidata_id '
              'last_edit source_title source_url source_revision_id license phone').split()
    op.create_table('places', sa.Column('id', sa.Text, primary_key=True), *(sa.Column(name, sa.Text) for name in fields),
        sa.Column('lat', sa.Float), sa.Column('lon', sa.Float), sa.Column('price_min', sa.Numeric), sa.Column('price_max', sa.Numeric),
        sa.Column('price_as_of_year', sa.Integer), sa.Column('hours_json', sa.JSON), sa.Column('district_center', sa.JSON),
        sa.Column('interest_tags', pg.ARRAY(sa.Text)), sa.Column('flags', pg.ARRAY(sa.Text)),
        sa.Column('retrieved_at', sa.DateTime(timezone=True)), sa.Column('search_text', pg.TSVECTOR), sa.Column('embedding', Vector(384)))
    op.create_index('ix_places_search', 'places', ['search_text'], postgresql_using='gin')
    op.create_index('ix_places_embedding', 'places', ['embedding'], postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_index('ix_places_city_category', 'places', ['city', 'category'])


def downgrade():
    op.drop_table('places')
