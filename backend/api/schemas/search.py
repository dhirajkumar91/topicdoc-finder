from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(
        min_length=3,
        max_length=1000,
        description="Research topic or question to search for.",
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of research papers to return.",
    )


class PassageBlock(BaseModel):
    """A display-oriented passage block linked to original PDF offsets."""

    type: str = Field(
        description="Block type: heading, paragraph, list_item, or metadata."
    )
    text: str
    source_start: int | None = None
    source_end: int | None = None


class RelevantPassage(BaseModel):
    """A passage extracted from the original PDF page text."""

    chunk_id: str
    chunk_index: int
    section_chunk_index: int | None = None
    section_title: str | None = None
    parent_section_title: str | None = None

    page_start: int | None = None
    page_end: int | None = None
    page_number: int | None = None

    source_start: int | None = None
    source_end: int | None = None
    source_precision: str | None = None
    source_spans: list[dict] = Field(default_factory=list)

    blocks: list[PassageBlock] = Field(default_factory=list)

    similarity_score: float | None = None
    hybrid_score: float | None = None
    relevance_score: float | None = None
    hybrid_rank: int | None = None
    semantic_rank: int | None = None
    lexical_rank: int | None = None

    # Optional for compact responses; blocks are the primary display content.
    content: str | None = None


class RelevantTable(BaseModel):
    table_id: str
    document_id: str

    title: str | None = None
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

    similarity_score: float


class ResearchPaperResult(BaseModel):
    document_id: str
    title: str | None = None
    abstract: str | None = None
    authors: list[str] = Field(default_factory=list)
    published_date: str | None = None
    source_name: str | None = None
    source_url: str | None = None
    pdf_url: str | None = None

    # Deliberately excludes server-local file_path.
    similarity_score: float | None = None
    hybrid_score: float | None = None
    relevance_score: float | None = None
    hybrid_rank: int | None = None
    semantic_rank: int | None = None
    lexical_rank: int | None = None

    retrieved_chunk_count: int
    relevant_passages: list[RelevantPassage]

    # Kept as an empty compatibility field; tables are returned at the response root.
    relevant_tables: list[RelevantTable] = Field(default_factory=list)


class SearchResponse(BaseModel):
    query: str
    total_results: int
    results: list[ResearchPaperResult]
    total_tables: int
    relevant_tables: list[RelevantTable]
