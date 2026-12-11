"""create research sessions (Recents) and their entries

Revision ID: f3a8c1d2e4b7
Revises: c973120ea241
Create Date: 2026-12-11
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "f3a8c1d2e4b7"
down_revision: Union[str, Sequence[str], None] = "c973120ea241"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_id", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("title_generated", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("kind", sa.String(40), nullable=False, server_default="search"),
        sa.Column("pinned", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_research_sessions_owner_activity",
        "research_sessions",
        ["owner_id", "last_activity_at"],
    )

    op.create_table(
        "research_session_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("research_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("query", sa.Text, nullable=False),
        sa.Column("result_snapshot", postgresql.JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        "ix_research_session_entries_session_id",
        "research_session_entries",
        ["session_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_research_session_entries_session_id", table_name="research_session_entries")
    op.drop_table("research_session_entries")
    op.drop_index("ix_research_sessions_owner_activity", table_name="research_sessions")
    op.drop_table("research_sessions")
