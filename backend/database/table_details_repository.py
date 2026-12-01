from uuid import UUID

from sqlalchemy import select

from database.models import Document, DocumentTable
from database.session import SessionLocal


def get_table_details(table_id: UUID):
    """
    Fetch the full extraction details for one table.

    The table must belong to a document whose processing_status is
    "completed". No server-local file paths or embeddings are returned.
    """

    statement = (
        select(
            DocumentTable.id.label("table_id"),
            DocumentTable.document_id,
            DocumentTable.table_index,
            DocumentTable.table_number,
            DocumentTable.table_title,
            DocumentTable.section_title,
            DocumentTable.parent_section_title,
            DocumentTable.page_start,
            DocumentTable.page_end,
            DocumentTable.column_headers,
            DocumentTable.table_data,
            DocumentTable.raw_table_data,
            DocumentTable.table_text,
            DocumentTable.footnotes,
            DocumentTable.page_fragments,
            DocumentTable.coordinates,
            Document.title.label("document_title"),
            Document.source_name,
            Document.source_url,
            Document.pdf_url,
        )
        .join(Document, Document.id == DocumentTable.document_id)
        .where(
            DocumentTable.id == table_id,
            Document.processing_status == "completed",
        )
    )

    with SessionLocal() as session:
        result = session.execute(statement).mappings().first()

    if result is None:
        return None

    return dict(result)
