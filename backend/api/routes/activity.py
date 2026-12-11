"""Recents: the caller's saved research sessions."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from api.client_identity import required_client_id
from api.schemas.activity import ActivityDetail, ActivityItem, ActivityList, ActivityUpdate
from database.research_session_repository import (
    delete_session,
    get_session,
    list_sessions,
    update_session,
)

router = APIRouter()


@router.get("/", response_model=ActivityList)
def list_activity(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    client_id: str = Depends(required_client_id),
):
    items, has_more = list_sessions(client_id, limit=limit, offset=offset)
    return {"items": items, "has_more": has_more}


@router.get("/{session_id}", response_model=ActivityDetail)
def get_activity(session_id: str, client_id: str = Depends(required_client_id)):
    session = get_session(client_id, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session


@router.patch("/{session_id}", response_model=ActivityItem)
def update_activity(
    session_id: str,
    changes: ActivityUpdate,
    client_id: str = Depends(required_client_id),
):
    if changes.title is None and changes.pinned is None:
        raise HTTPException(status_code=400, detail="Nothing to update.")
    session = update_session(client_id, session_id, title=changes.title, pinned=changes.pinned)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session


@router.delete("/{session_id}", status_code=204)
def delete_activity(session_id: str, client_id: str = Depends(required_client_id)):
    if not delete_session(client_id, session_id):
        raise HTTPException(status_code=404, detail="Session not found.")
    return Response(status_code=204)
