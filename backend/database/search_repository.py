import math
import re

from sqlalchemy import Float, and_, case, func, or_, select

from database.models import Document, DocumentPage, DocumentChunk, DocumentTable
from database.session import SessionLocal

EMBEDDING_DIMENSION = 768

LEXICAL_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being",
    "but", "by", "for", "from", "had", "has", "have", "he", "her",
    "hers", "him", "his", "how", "i", "if", "in", "into", "is",
    "it", "its", "me", "my", "of", "on", "or", "our", "ours",
    "she", "so", "than", "that", "the", "their", "theirs", "them",
    "then", "there", "these", "they", "this", "those", "to", "too",
    "us", "was", "we", "were", "what", "when", "where", "which",
    "who", "why", "will", "with", "you", "your",
}


def validate_query_embedding(query_embedding):
    """Validate and normalize a query embedding."""
    if not isinstance(query_embedding, (list, tuple)):
        raise TypeError("Query embedding must be a list or tuple.")
    if len(query_embedding) != EMBEDDING_DIMENSION:
        raise ValueError(
            f"Query embedding must contain {EMBEDDING_DIMENSION} dimensions."
        )
    if not all(
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        for value in query_embedding
    ):
        raise ValueError("Query embedding must contain only finite numbers.")
    return [float(value) for value in query_embedding]


def normalize_lexical_query(query):
    """Normalize separators; e.g. COVID-19 becomes COVID 19."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")
    normalized = re.sub(r"[-_/]+", " ", query.strip())
    return re.sub(r"\\s+", " ", normalized)


def extract_lexical_terms(query):
    """Return unique meaningful query terms in their original order."""
    normalized = normalize_lexical_query(query)
    raw_terms = re.findall(r"[A-Za-z0-9]+", normalized.lower())
    terms = []
    seen = set()
    for term in raw_terms:
        if term not in LEXICAL_STOP_WORDS and term not in seen:
            seen.add(term)
            terms.append(term)
    if not terms:
        raise ValueError(
            "Search query must contain at least one meaningful search term."
        )
    return normalized, terms


def _chunk_result_mapping(
    result_data,
    *,
    distance=None,
    lexical_score=None,
    lexical_match_count=None,
    lexical_coverage=None,
    lexical_phrase_match=None,
):
    """Convert a selected chunk row into the common repository result shape."""
    item = {
        "chunk_id": result_data["chunk_id"],
        "document_id": result_data["document_id"],
        "chunk_index": result_data["chunk_index"],
        "section_chunk_index": result_data["section_chunk_index"],
        "section_title": result_data["section_title"],
        "parent_section_title": result_data["parent_section_title"],
        "page_start": result_data["page_start"],
        "page_end": result_data["page_end"],
        "content": result_data["content"],
        "character_count": result_data["character_count"],
        "source_spans": result_data["source_spans"],
        "title": result_data["title"],
        "abstract": result_data["abstract"],
        "authors": result_data["authors"],
        "published_date": result_data["published_date"],
        "source_name": result_data["source_name"],
        "source_url": result_data["source_url"],
        "pdf_url": result_data["pdf_url"],
        "file_path": result_data["file_path"],
        "original_filename": result_data["original_filename"],
    }
    if distance is not None:
        cosine_distance = float(distance)
        item["cosine_distance"] = cosine_distance
        item["similarity_score"] = 1.0 - cosine_distance
    if lexical_score is not None:
        item["lexical_score"] = float(lexical_score)
    if lexical_match_count is not None:
        item["lexical_match_count"] = int(lexical_match_count)
    if lexical_coverage is not None:
        item["lexical_coverage"] = float(lexical_coverage)
    if lexical_phrase_match is not None:
        item["lexical_phrase_match"] = bool(lexical_phrase_match)
    return item


def _chunk_document_columns():
    """Columns shared by semantic and lexical chunk retrieval."""
    return (
        DocumentChunk.id.label("chunk_id"),
        DocumentChunk.document_id,
        DocumentChunk.chunk_index,
        DocumentChunk.section_chunk_index,
        DocumentChunk.section_title,
        DocumentChunk.parent_section_title,
        DocumentChunk.page_start,
        DocumentChunk.page_end,
        DocumentChunk.content,
        DocumentChunk.character_count,
        DocumentChunk.source_spans,
        Document.title,
        Document.abstract,
        Document.authors,
        Document.published_date,
        Document.source_name,
        Document.source_url,
        Document.pdf_url,
        Document.file_path,
        Document.original_filename,
    )


def semantic_search(query_embedding, limit=10):
    """Retrieve the most semantically relevant document chunks."""
    query_embedding = validate_query_embedding(query_embedding)
    if limit <= 0:
        raise ValueError("Search limit must be greater than 0.")

    distance = DocumentChunk.embedding.cosine_distance(
        query_embedding
    ).label("distance")
    statement = (
        select(*_chunk_document_columns(), distance)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.processing_status == "completed")
        .order_by(distance.asc())
        .limit(limit)
    )
    with SessionLocal() as session:
        results = session.execute(statement).all()

    return [
        _chunk_result_mapping(
            result._mapping,
            distance=result._mapping["distance"],
        )
        for result in results
    ]


def lexical_search(query, limit=50):
    """
    Retrieve lexical passage candidates using flexible term matching.

    Each meaningful term is evaluated independently against chunk and
    document tsvectors. A passage must match at least half the meaningful
    terms (rounded up, minimum one). Passage matches are weighted more
    heavily than title/abstract matches. Ordered phrase matches receive
    an additional ranking bonus. Results remain compatible with RRF.
    """
    if limit <= 0:
        raise ValueError("Search limit must be greater than 0.")

    normalized_query, terms = extract_lexical_terms(query)
    term_queries = [
        func.plainto_tsquery("english", term)
        for term in terms
    ]

    chunk_matches = [
        DocumentChunk.search_vector.op("@@")(term_query)
        for term_query in term_queries
    ]
    document_matches = [
        Document.search_vector.op("@@")(term_query)
        for term_query in term_queries
    ]

    chunk_match_count = sum(
        case((match, 1), else_=0) for match in chunk_matches
    ).label("lexical_match_count")

    document_match_count = sum(
        case((match, 1), else_=0) for match in document_matches
    )

    minimum_matches = max(1, math.ceil(len(terms) / 2))

    chunk_rank = sum(
        func.ts_rank_cd(DocumentChunk.search_vector, term_query)
        for term_query in term_queries
    )
    document_rank = sum(
        func.ts_rank_cd(Document.search_vector, term_query)
        for term_query in term_queries
    )

    phrase_query = func.phraseto_tsquery("english", normalized_query)
    phrase_match = DocumentChunk.search_vector.op("@@")(phrase_query)
    phrase_rank = func.ts_rank_cd(
        DocumentChunk.search_vector, phrase_query
    )

    lexical_score = (
        (chunk_match_count * 2.0)
        + (document_match_count * 0.5)
        + (chunk_rank * 2.0)
        + (document_rank * 0.5)
        + (case((phrase_match, 1.0), else_=0.0) * 2.0)
        + (phrase_rank * 2.0)
    ).label("lexical_score")

    lexical_coverage = (
        chunk_match_count.cast(Float) / float(len(terms))
    ).label("lexical_coverage")

    statement = (
        select(
            *_chunk_document_columns(),
            lexical_score,
            chunk_match_count,
            lexical_coverage,
            phrase_match.label("lexical_phrase_match"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            Document.processing_status == "completed",
            chunk_match_count >= minimum_matches,
        )
        .order_by(
            lexical_score.desc(),
            chunk_match_count.desc(),
            DocumentChunk.id,
        )
        .limit(limit)
    )

    with SessionLocal() as session:
        results = session.execute(statement).all()

    search_results = []
    for result in results:
        row = result._mapping
        search_results.append(
            _chunk_result_mapping(
                row,
                lexical_score=row["lexical_score"],
                lexical_match_count=row["lexical_match_count"],
                lexical_coverage=row["lexical_coverage"],
                lexical_phrase_match=row["lexical_phrase_match"],
            )
        )
    return search_results


def semantic_table_search(query_embedding, limit=10):
    """Retrieve semantically relevant structured tables."""
    query_embedding = validate_query_embedding(query_embedding)
    if limit <= 0:
        raise ValueError("Search limit must be greater than 0.")

    distance = DocumentTable.embedding.cosine_distance(
        query_embedding
    ).label("distance")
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
            Document.title,
            Document.abstract,
            Document.authors,
            Document.published_date,
            Document.source_name,
            Document.source_url,
            Document.pdf_url,
            Document.file_path,
            Document.original_filename,
            distance,
        )
        .join(Document, Document.id == DocumentTable.document_id)
        .where(Document.processing_status == "completed")
        .order_by(distance.asc())
        .limit(limit)
    )
    with SessionLocal() as session:
        results = session.execute(statement).all()

    search_results = []
    for result in results:
        row = result._mapping
        cosine_distance = float(row["distance"])
        search_results.append(
            {
                "table_id": row["table_id"],
                "document_id": row["document_id"],
                "table_index": row["table_index"],
                "table_number": row["table_number"],
                "table_title": row["table_title"],
                "section_title": row["section_title"],
                "parent_section_title": row["parent_section_title"],
                "page_start": row["page_start"],
                "page_end": row["page_end"],
                "column_headers": row["column_headers"],
                "table_data": row["table_data"],
                "raw_table_data": row["raw_table_data"],
                "table_text": row["table_text"],
                "footnotes": row["footnotes"],
                "page_fragments": row["page_fragments"],
                "coordinates": row["coordinates"],
                "title": row["title"],
                "abstract": row["abstract"],
                "authors": row["authors"],
                "published_date": row["published_date"],
                "source_name": row["source_name"],
                "source_url": row["source_url"],
                "pdf_url": row["pdf_url"],
                "file_path": row["file_path"],
                "original_filename": row["original_filename"],
                "cosine_distance": cosine_distance,
                "similarity_score": 1.0 - cosine_distance,
            }
        )
    return search_results


def get_original_pages_for_chunks(chunks):
    """Retrieve canonical original PDF page text for matched chunks."""
    if not chunks:
        return {}

    conditions = []
    for chunk in chunks:
        conditions.append(
            and_(
                DocumentPage.document_id == chunk["document_id"],
                DocumentPage.page_number >= chunk["page_start"],
                DocumentPage.page_number <= chunk["page_end"],
            )
        )

    statement = (
        select(
            DocumentPage.document_id,
            DocumentPage.page_number,
            DocumentPage.original_text,
        )
        .where(or_(*conditions))
        .order_by(DocumentPage.document_id, DocumentPage.page_number)
    )
    with SessionLocal() as session:
        results = session.execute(statement).all()

    original_pages = {}
    for result in results:
        original_pages[(result.document_id, result.page_number)] = {
            "page_number": result.page_number,
            "content": result.original_text,
        }
    return original_pages
