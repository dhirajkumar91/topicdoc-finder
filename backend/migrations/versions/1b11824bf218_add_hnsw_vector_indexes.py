"""add HNSW vector indexes

Revision ID: 1b11824bf218
Revises: 635db2d97b38
Create Date: 2026-11-27 14:23:23.579996

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1b11824bf218'
down_revision: Union[str, Sequence[str], None] = '635db2d97b38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # HNSW index for document text embeddings
    op.execute("""
        CREATE INDEX ix_document_chunks_embedding_hnsw
        ON document_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
    """)

    # HNSW index for structured table embeddings
    op.execute("""
        CREATE INDEX ix_document_tables_embedding_hnsw
        ON document_tables
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
    """)


def downgrade() -> None:
    # Remove table embedding index
    op.execute("""
        DROP INDEX IF EXISTS ix_document_tables_embedding_hnsw;
    """)

    # Remove text embedding index
    op.execute("""
        DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw;
    """)
