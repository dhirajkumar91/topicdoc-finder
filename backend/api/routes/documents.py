from typing import Literal

from fastapi import APIRouter, Query

from database.document_repository import list_documents_page

router = APIRouter()


@router.get("/")
def list_documents(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(
        default=None,
        max_length=200,
        description=(
            "Matches title, filename, source, DOI, external ID and authors "
            "across the whole library; every word must match."
        ),
    ),
    status: Literal["pending", "processing", "completed", "failed"] | None = Query(
        default=None,
        description="Only documents with this processing status.",
    ),
):
    page = list_documents_page(
        limit=limit,
        offset=offset,
        search=search.strip() if search else None,
        status=status,
    )

    return {
        "total_returned": len(page["documents"]),
        "total": page["total"],
        "limit": limit,
        "offset": offset,
        "documents": page["documents"],
        "status_counts": page["status_counts"],
        "library": page["library"],
    }
