"""Nullable synthetic hotel locations; preserve old rows."""
from alembic import op
import sqlalchemy as sa

revision = '20261204_hotel_locations'
down_revision = '20261201_places'
branch_labels = None
depends_on = None


def upgrade():
    for name, kind in [('latitude', sa.Float()), ('longitude', sa.Float()), ('neighborhood', sa.String(255))]:
        op.add_column('hotels', sa.Column(name, kind, nullable=True))


def downgrade():
    for name in ['neighborhood', 'longitude', 'latitude']:
        op.drop_column('hotels', name)
