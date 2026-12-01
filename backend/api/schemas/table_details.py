from pydantic import BaseModel


class TableDetailsResponse(BaseModel):
    table_id: str
    document_id: str

    document_title: str | None = None
    source_name: str | None = None
    source_url: str | None = None
    pdf_url: str | None = None

    table_index: int
    table_number: int | None = None
    table_title: str | None = None
    section_title: str | None = None
    parent_section_title: str | None = None
    page_start: int
    page_end: int

    column_headers: list | None = None
    table_data: list
    raw_table_data: list | None = None
    table_text: str | None = None
    footnotes: list | None = None
    page_fragments: list | None = None
    coordinates: list | dict | None = None
