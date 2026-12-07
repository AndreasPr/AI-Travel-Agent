"""Optional prose contextual vectors; preserve text, IDs and original vectors."""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = '20261206_prose_context'
down_revision = '20261206_retrieval_variants'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('document_chunks', sa.Column('embedding_context', Vector(384), nullable=True))


def downgrade():
    op.drop_column('document_chunks', 'embedding_context')
