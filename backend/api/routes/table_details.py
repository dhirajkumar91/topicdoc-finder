from uuid import UUID

from fastapi import APIRouter, HTTPException

from api.schemas.table_details import TableDetailsResponse
from database.table_details_repository import get_table_details


router = APIRouter()


@router.get(
    "/{table_id}",
    response_model=TableDetailsResponse,
)
def table_details_endpoint(table_id: UUID):
    """
    Return full extraction details for a single table.

    Example:
        GET /api/tables/{table_id}
    """

    table = get_table_details(table_id)

    if table is None:
        raise HTTPException(
            status_code=404,
            detail="Table not found.",
        )

    # Convert UUID values to strings for the response model.
    table["table_id"] = str(table["table_id"])
    table["document_id"] = str(table["document_id"])

    return table
