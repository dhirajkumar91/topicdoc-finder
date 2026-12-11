import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base


class ResearchSession(Base):
    """One item in a user's Recents list (currently: one search).

    ``owner_id`` is an anonymous browser id until accounts exist; it will
    then hold the authenticated user's id with no schema change.
    """

    __tablename__ = "research_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # Whether ``title`` came from the language model (False = query fallback).
    title_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    kind: Mapped[str] = mapped_column(String(40), nullable=False, default="search", server_default="search")
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Drives Recents ordering; changes only on new activity, not on rename/pin.
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    entries: Mapped[list["ResearchSessionEntry"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ResearchSessionEntry.created_at",
    )

    __table_args__ = (
        Index("ix_research_sessions_owner_activity", "owner_id", "last_activity_at"),
    )


class ResearchSessionEntry(Base):
    """One query inside a session, with the results as they were returned."""

    __tablename__ = "research_session_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("research_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    # Search response payload; per-document summaries are merged in as they arrive.
    result_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    session: Mapped[ResearchSession] = relationship(back_populates="entries")
