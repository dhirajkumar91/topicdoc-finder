"""Who is making the request.

Until accounts exist, the frontend generates a random id once per browser
and sends it as ``X-Client-Id``. When login is added, replace these
dependencies with ones that return the authenticated user's id; nothing
that stores or reads sessions needs to change.
"""

import re

from fastapi import Header, HTTPException

CLIENT_ID_HEADER = "X-Client-Id"
_CLIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def _validate(value):
    value = (value or "").strip()
    return value if _CLIENT_ID_PATTERN.fullmatch(value) else None


def optional_client_id(x_client_id: str | None = Header(default=None, alias=CLIENT_ID_HEADER)):
    """The caller's id, or None (the request still works, nothing is saved)."""
    return _validate(x_client_id)


def required_client_id(x_client_id: str | None = Header(default=None, alias=CLIENT_ID_HEADER)):
    """The caller's id; rejects the request when it is missing or malformed."""
    client_id = _validate(x_client_id)
    if client_id is None:
        raise HTTPException(
            status_code=400,
            detail=f"A valid {CLIENT_ID_HEADER} header is required.",
        )
    return client_id
