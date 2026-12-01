"""add full-text search vectors and GIN indexes

Revision ID: b71c4a9d2f60
Revises: e9569e77e362
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "b71c4a9d2f60"
down_revision: Union[str, Sequence[str], None] = "e9569e77e362"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Generated columns are populated for existing rows and automatically
    # updated by PostgreSQL when their source text changes.
    op.add_column(
        "documents",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('english'::regconfig, "
                "coalesce(title, '') || ' ' || coalesce(abstract, ''))",
                persisted=True,
            ),
            nullable=False,
        ),
    )

    op.add_column(
        "document_chunks",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('english'::regconfig, "
                "coalesce(content, '') || ' ' || "
                "coalesce(section_title, '') || ' ' || "
                "coalesce(parent_section_title, ''))",
                persisted=True,
            ),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_documents_search_vector",
        "documents",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )

    op.create_index(
        "ix_document_chunks_search_vector",
        "document_chunks",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_document_chunks_search_vector",
        table_name="document_chunks",
    )
    op.drop_index(
        "ix_documents_search_vector",
        table_name="documents",
    )

    op.drop_column("document_chunks", "search_vector")
    op.drop_column("documents", "search_vector")
