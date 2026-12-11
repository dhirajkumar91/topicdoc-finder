"""Persistence for research sessions (the sidebar's Recents list).

Every read and write is scoped to ``owner_id`` so one browser (later: one
user) can never see or change another's sessions.
"""

import math
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, update

from database.models.research_session import ResearchSession, ResearchSessionEntry
from database.session import SessionLocal

MAX_TITLE_CHARS = 200
# Questions allowed in one research session (chat). Keep in step with
# MAX_QUESTIONS_PER_CHAT in frontend/src/pages/UserSearch.jsx.
MAX_ENTRIES_PER_SESSION = 10


class SessionFullError(Exception):
    """The session already holds MAX_ENTRIES_PER_SESSION questions."""


def _as_uuid(value):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _now():
    return datetime.now(timezone.utc)


def _json_safe(value):
    """PostgreSQL JSONB rejects NaN/Infinity; store those scores as null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _summary_row(session):
    return {
        "id": str(session.id),
        "title": session.title,
        "kind": session.kind,
        "pinned": session.pinned,
        "title_generated": session.title_generated,
        "created_at": session.created_at.isoformat() if session.created_at else None,
        "last_activity_at": session.last_activity_at.isoformat() if session.last_activity_at else None,
    }


def create_search_session(owner_id, query, snapshot, title):
    """Create a session holding one search entry. Returns (session_id, entry_id)."""
    with SessionLocal() as db:
        session = ResearchSession(
            owner_id=owner_id,
            title=title[:MAX_TITLE_CHARS],
            title_generated=False,
            kind="search",
            last_activity_at=_now(),
        )
        entry = ResearchSessionEntry(query=query, result_snapshot=_json_safe(snapshot))
        session.entries.append(entry)
        db.add(session)
        db.commit()
        return str(session.id), str(entry.id)


def find_session(owner_id, session_id):
    """True when the caller owns this (not deleted) session."""
    session_uuid = _as_uuid(session_id)
    if session_uuid is None:
        return False
    with SessionLocal() as db:
        return db.execute(
            select(ResearchSession.id).where(
                ResearchSession.id == session_uuid,
                ResearchSession.owner_id == owner_id,
                ResearchSession.deleted_at.is_(None),
            )
        ).first() is not None


def count_entries(owner_id, session_id):
    """Questions in the caller's session, or None when it does not exist."""
    if not find_session(owner_id, session_id):
        return None
    with SessionLocal() as db:
        return db.execute(
            select(func.count(ResearchSessionEntry.id)).where(
                ResearchSessionEntry.session_id == _as_uuid(session_id)
            )
        ).scalar_one()


def append_search_entry(owner_id, session_id, query, snapshot):
    """Add a follow-up question to an existing session.

    Returns (entry_id, entry_count), or None when the session does not exist
    (or belongs to someone else). Raises SessionFullError at the limit. The
    session row is locked so two parallel requests cannot pass the limit.
    """
    session_uuid = _as_uuid(session_id)
    if session_uuid is None:
        return None
    with SessionLocal() as db:
        session = db.execute(
            select(ResearchSession)
            .where(
                ResearchSession.id == session_uuid,
                ResearchSession.owner_id == owner_id,
                ResearchSession.deleted_at.is_(None),
            )
            .with_for_update()
        ).scalar_one_or_none()
        if session is None:
            return None
        count = db.execute(
            select(func.count(ResearchSessionEntry.id)).where(
                ResearchSessionEntry.session_id == session_uuid
            )
        ).scalar_one()
        if count >= MAX_ENTRIES_PER_SESSION:
            raise SessionFullError()
        entry = ResearchSessionEntry(
            session_id=session_uuid,
            query=query,
            result_snapshot=_json_safe(snapshot),
        )
        db.add(entry)
        session.last_activity_at = _now()
        db.commit()
        return str(entry.id), count + 1


def set_generated_title(session_id, title):
    """Store a model-written title unless the user has renamed it meanwhile."""
    session_uuid = _as_uuid(session_id)
    if session_uuid is None or not title:
        return
    with SessionLocal() as db:
        db.execute(
            update(ResearchSession)
            .where(
                ResearchSession.id == session_uuid,
                ResearchSession.title_generated.is_(False),
            )
            .values(title=title[:MAX_TITLE_CHARS], title_generated=True)
        )
        db.commit()


def attach_document_summary(owner_id, entry_id, document_id, summary):
    """Merge one per-document summary into an entry's saved results.

    The row is locked for the read-modify-write because the frontend fetches
    several summaries in parallel for the same entry.
    Returns True when the entry was found and updated.
    """
    entry_uuid = _as_uuid(entry_id)
    if entry_uuid is None:
        return False

    with SessionLocal() as db:
        entry = db.execute(
            select(ResearchSessionEntry)
            .join(ResearchSession, ResearchSession.id == ResearchSessionEntry.session_id)
            .where(
                ResearchSessionEntry.id == entry_uuid,
                ResearchSession.owner_id == owner_id,
                ResearchSession.deleted_at.is_(None),
            )
            .with_for_update(of=ResearchSessionEntry)
        ).scalar_one_or_none()
        if entry is None:
            return False

        snapshot = dict(entry.result_snapshot or {})
        results = list(snapshot.get("results") or [])
        changed = False
        for index, paper in enumerate(results):
            if isinstance(paper, dict) and str(paper.get("document_id")) == str(document_id):
                results[index] = {**paper, "summary": _json_safe(summary)}
                changed = True
        if changed:
            snapshot["results"] = results
            entry.result_snapshot = snapshot  # reassign so SQLAlchemy writes the JSONB
            db.commit()
        return changed


def list_sessions(owner_id, limit=30, offset=0):
    """Pinned sessions first, then most recent activity. Returns (items, has_more)."""
    with SessionLocal() as db:
        rows = db.execute(
            select(ResearchSession)
            .where(ResearchSession.owner_id == owner_id, ResearchSession.deleted_at.is_(None))
            .order_by(ResearchSession.pinned.desc(), ResearchSession.last_activity_at.desc())
            .offset(offset)
            .limit(limit + 1)
        ).scalars().all()
    return [_summary_row(row) for row in rows[:limit]], len(rows) > limit


def get_session(owner_id, session_id):
    """One session with its entries and saved results, or None."""
    session_uuid = _as_uuid(session_id)
    if session_uuid is None:
        return None
    with SessionLocal() as db:
        session = db.execute(
            select(ResearchSession).where(
                ResearchSession.id == session_uuid,
                ResearchSession.owner_id == owner_id,
                ResearchSession.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if session is None:
            return None
        return {
            **_summary_row(session),
            "entries": [
                {
                    "id": str(entry.id),
                    "query": entry.query,
                    "result_snapshot": entry.result_snapshot,
                    "created_at": entry.created_at.isoformat() if entry.created_at else None,
                }
                for entry in session.entries
            ],
        }


def update_session(owner_id, session_id, title=None, pinned=None):
    """Rename and/or pin. A rename marks the title as user-chosen. Returns row or None."""
    session_uuid = _as_uuid(session_id)
    if session_uuid is None:
        return None
    with SessionLocal() as db:
        session = db.execute(
            select(ResearchSession).where(
                ResearchSession.id == session_uuid,
                ResearchSession.owner_id == owner_id,
                ResearchSession.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if session is None:
            return None
        if title is not None:
            session.title = title[:MAX_TITLE_CHARS]
            # Stops a late model-generated title from overwriting the rename.
            session.title_generated = True
        if pinned is not None:
            session.pinned = pinned
        db.commit()
        db.refresh(session)
        return _summary_row(session)


def delete_session(owner_id, session_id):
    """Soft delete. Returns True when a session was deleted."""
    session_uuid = _as_uuid(session_id)
    if session_uuid is None:
        return False
    with SessionLocal() as db:
        result = db.execute(
            update(ResearchSession)
            .where(
                ResearchSession.id == session_uuid,
                ResearchSession.owner_id == owner_id,
                ResearchSession.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )
        db.commit()
        return result.rowcount > 0
