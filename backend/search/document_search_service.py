"""Document-level search orchestration combining hybrid retrieval, reranking, and gating."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from database.search_repository import (
    get_document_summary_fallbacks,
    get_original_pages_for_chunks,
)
from search.cross_encoder_reranker import (
    rerank_chunks,
    rerank_documents,
    rerank_tables,
)
from search.passage_extractor import (
    _build_passage_blocks,
    _chunk_rank_score,
    get_original_passages,
)
from search.relevance_gating import (
    best_chunk_semantic_similarity,
    best_semantic_similarity,
    compute_document_alignment,
    compute_document_relevance_score as _document_reranker_score,
    filter_relevant_passages,
    is_relevant_document as _is_relevant_document,
    is_relevant_table as _is_relevant_table,
)
from search.semantic_search_service import (
    diversify_chunks_by_document,
    diversify_tables_by_document,
    search_document_content,
)


def get_fallback_title(paper):
    """Return the paper title or a readable filename fallback."""
    title = paper.get("title")
    if title and title.strip():
        return title.strip()

    filename = paper.get("original_filename")
    if filename:
        filename = Path(filename).stem
        filename = filename.replace("_", " ").replace("-", " ")
        return filename.strip()

    return "Untitled research paper"


def normalize_source_name(source_name):
    """Convert source labels into user-friendly names."""
    if not source_name:
        return "Unknown source"

    source_name = source_name.strip().lower()
    source_labels = {
        "local": "Local PDF",
        "arxiv": "arXiv",
        "crossref": "Crossref",
        "pubmed": "PubMed",
        "core": "CORE",
        "openalex": "OpenAlex",
        "semantic_scholar": "Semantic Scholar",
    }

    return source_labels.get(
        source_name,
        source_name.replace("_", " ").title(),
    )


def _is_bibliography_table(table):
    """Return True if the table belongs to a References / Bibliography section."""
    section = str(table.get("section_title") or "").strip().lower()
    return section in {"references", "bibliography"}


def _score_document_headers(query, grouped_documents):
    """Score title + abstract/summary fallback once per candidate document."""
    if not grouped_documents:
        return {}, {}

    missing_abstract_ids = [
        doc_id
        for doc_id, chunks in grouped_documents.items()
        if not (chunks[0].get("abstract") or "").strip()
    ]
    summary_fallbacks = (
        get_document_summary_fallbacks(missing_abstract_ids)
        if missing_abstract_ids
        else {}
    )

    doc_candidates = []
    for doc_id, chunks in grouped_documents.items():
        first_chunk = chunks[0]
        abstract = first_chunk.get("abstract")
        summary_fallback = summary_fallbacks.get(doc_id)
        title = get_fallback_title(first_chunk)
        if not title and not (abstract or summary_fallback):
            continue
        doc_candidates.append({
            "document_id": doc_id,
            "title": title,
            "abstract": abstract,
            "summary_fallback": summary_fallback,
        })

    if not doc_candidates:
        return {}, summary_fallbacks

    reranked = rerank_documents(
        query=query,
        candidates=doc_candidates,
        top_k=len(doc_candidates),
    )
    scores = {
        str(item["document_id"]): item.get("document_header_reranker_score")
        for item in reranked
    }
    return scores, summary_fallbacks


def search_research_papers(
    query,
    limit=10,
    chunk_pool_size=50,
    passages_per_document=2,
    table_pool_size=50,
    tables_per_document=2,
):
    """Search document passages and tables independently with relevance gating.

    Pipeline:
    1. Hybrid chunk + table retrieval + evidence filtering (`search_document_content`)
    2. Cross-encoder reranking (`rerank_chunks`, `rerank_tables`) before diversification
    3. Per-document diversification (`max_per_document=3`)
    4. Document header reranking + multi-signal query alignment & relevance gating
    5. Canonical PDF passage slicing with table exclusion & tangential pruning

    Returns:
        {
            "results": [...],
            "relevant_tables": [...]
        }
    """
    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")
    if limit <= 0:
        raise ValueError("Document limit must be greater than 0.")
    if chunk_pool_size <= 0:
        raise ValueError("Chunk pool size must be greater than 0.")
    if passages_per_document <= 0:
        raise ValueError("Passages per document must be greater than 0.")
    if table_pool_size <= 0:
        raise ValueError("Table pool size must be greater than 0.")
    if tables_per_document <= 0:
        raise ValueError("Tables per document must be greater than 0.")

    cleaned_query = query.strip()

    search_results = search_document_content(
        query=cleaned_query,
        chunk_limit=chunk_pool_size,
        table_limit=table_pool_size,
    )

    chunk_results = search_results.get("chunks", [])
    table_results = search_results.get("tables", [])

    # Rerank top 50 evidence-bearing candidates BEFORE per-document diversification.
    chunk_results = rerank_chunks(
        query=cleaned_query,
        candidates=chunk_results,
        top_k=50,
    )
    table_results = rerank_tables(
        query=cleaned_query,
        candidates=table_results,
        top_k=50,
    )

    chunk_results = diversify_chunks_by_document(
        chunks=chunk_results,
        limit=chunk_pool_size,
        max_per_document=3,
    )
    table_results = diversify_tables_by_document(
        tables=table_results,
        limit=table_pool_size,
        max_per_document=3,
    )

    original_pages = get_original_pages_for_chunks(chunk_results)

    grouped_documents = defaultdict(list)
    for chunk in chunk_results:
        grouped_documents[chunk["document_id"]].append(chunk)

    grouped_tables = defaultdict(list)
    for table in table_results:
        grouped_tables[table["document_id"]].append(table)

    header_scores = {}
    summary_fallbacks = {}
    if grouped_documents:
        header_scores, summary_fallbacks = _score_document_headers(
            cleaned_query,
            grouped_documents,
        )

    document_results = []
    qualified_doc_ids = set()

    for document_id, chunks in grouped_documents.items():
        chunks.sort(key=_chunk_rank_score, reverse=True)
        best_chunk = chunks[0]
        doc_id_str = str(document_id)

        header_score = header_scores.get(doc_id_str)
        best_sem_sim = best_semantic_similarity(chunks)
        best_chunk_sem_sim = best_chunk_semantic_similarity(chunks)
        alignment = compute_document_alignment(
            query=cleaned_query,
            title=get_fallback_title(best_chunk),
            abstract=best_chunk.get("abstract"),
            summary_fallback=summary_fallbacks.get(document_id),
            chunks=chunks,
        )
        document_relevance_score = _document_reranker_score(
            chunks,
            header_score=header_score,
            best_semantic_similarity=best_sem_sim,
            alignment=alignment,
        )

        if not _is_relevant_document(
            document_score=document_relevance_score,
            passage_score=best_chunk.get("reranker_score"),
            header_score=header_score,
            best_sem_sim=best_sem_sim,
            best_chunk_sem_sim=best_chunk_sem_sim,
            alignment=alignment,
        ):
            continue

        qualified_doc_ids.add(doc_id_str)

        document_tables = sorted(
            (
                table
                for table in grouped_tables.get(document_id, [])
                if not _is_bibliography_table(table)
            ),
            key=lambda table: table.get("table_reranker_score", float("-inf")),
            reverse=True,
        )

        original_passages = get_original_passages(
            chunks,
            original_pages,
            document_tables=document_tables,
        )
        filtered_passages = filter_relevant_passages(
            original_passages,
            limit=passages_per_document,
        )

        document_results.append({
            "document_id": doc_id_str,
            "document_relevance_score": document_relevance_score,
            "document_header_reranker_score": header_score,
            "title": get_fallback_title(best_chunk),
            "abstract": best_chunk.get("abstract"),
            "authors": best_chunk.get("authors") or [],
            "published_date": best_chunk.get("published_date"),
            "source_name": normalize_source_name(best_chunk.get("source_name")),
            "source_url": best_chunk.get("source_url"),
            "pdf_url": best_chunk.get("pdf_url"),
            "file_path": best_chunk.get("file_path"),
            "similarity_score": best_chunk.get(
                "similarity_score",
                best_chunk.get("relevance_score", 0.0),
            ),
            "hybrid_score": best_chunk.get("hybrid_score", 0.0),
            "reranker_score": best_chunk.get("reranker_score"),
            "reranker_rank": best_chunk.get("reranker_rank"),
            "ranking_stage": best_chunk.get("ranking_stage"),
            "relevance_score": best_chunk.get("relevance_score"),
            "hybrid_rank": best_chunk.get("hybrid_rank"),
            "semantic_rank": best_chunk.get("semantic_rank"),
            "lexical_rank": best_chunk.get("lexical_rank"),
            "retrieved_chunk_count": len(chunks),
            "relevant_passages": filtered_passages,
            "relevant_tables": [
                table
                for table in document_tables
                if _is_relevant_table(table, qualified_doc_ids)
            ][:tables_per_document],
        })

    # Drop tangentially matching documents (negative header reranker score)
    # when stronger topical matches exist, so off-topic papers do not pollute
    # broad queries.
    header_scored = [
        d for d in document_results
        if d.get("document_header_reranker_score") is not None
    ]
    if header_scored and any(
        d.get("document_header_reranker_score", 0) >= 0 for d in header_scored
    ):
        document_results = [
            d for d in document_results
            if d.get("document_header_reranker_score") is None
            or d.get("document_header_reranker_score", 0) >= 0
        ]

    document_results.sort(
        key=lambda document: (
            document.get("document_relevance_score")
            if document.get("document_relevance_score") is not None
            else document.get("reranker_score")
            if document.get("reranker_score") is not None
            else document.get("hybrid_score")
            if document.get("hybrid_score") is not None
            else document.get("relevance_score")
            if document.get("relevance_score") is not None
            else document.get("similarity_score") or 0.0
        ),
        reverse=True,
    )

    final_results = document_results[:limit]
    final_doc_ids = {doc["document_id"] for doc in final_results}

    relevant_tables = sorted(
        (
            table
            for table in table_results
            if _is_relevant_table(table, final_doc_ids)
            and not _is_bibliography_table(table)
        ),
        key=lambda table: table.get("table_reranker_score", float("-inf")),
        reverse=True,
    )

    return {
        "results": final_results,
        "relevant_tables": relevant_tables,
    }
