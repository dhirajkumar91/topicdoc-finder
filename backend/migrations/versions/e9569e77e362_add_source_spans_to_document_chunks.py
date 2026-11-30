
"""add source spans to document chunks

Revision ID: e9569e77e362
Revises: 8503e27cf8d5
Create Date: 2026-11-29 17:44:57.840258

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "e9569e77e362"
down_revision: Union[str, Sequence[str], None] = "8503e27cf8d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add source_spans JSONB column to document_chunks."""

    op.add_column(
        "document_chunks",
        sa.Column(
            "source_spans",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove source_spans column from document_chunks."""

    op.drop_column(
        "document_chunks",
        "source_spans",
    )
