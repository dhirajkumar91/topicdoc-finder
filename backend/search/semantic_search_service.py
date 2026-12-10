from embeddings.embedding_service import generate_query_embedding

from database.search_repository import (
    lexical_search,
    lexical_table_search,
    semantic_search,
    semantic_table_search,
)
from search.evidence_filtering import filter_evidence_chunks


RRF_K = 60


def reciprocal_rank_fusion(
    semantic_results,
    lexical_results,
    limit=50,
    rrf_k=RRF_K,
    id_field="chunk_id",
):
    """
    Combine semantic and lexical results using Reciprocal Rank Fusion.

    RRF uses result positions rather than adding cosine similarity and
    PostgreSQL ts_rank scores, because those scores have different scales.

    Each result keeps its original metadata and scores. The fused ranking
    is exposed separately as:
        - hybrid_score
        - semantic_rank
        - lexical_rank
        - hybrid_rank

    `similarity_score` remains the original cosine-derived value when
    available. It is not overwritten with the RRF score.
    """

    if limit <= 0:
        raise ValueError("Fusion limit must be greater than 0.")

    if rrf_k < 0:
        raise ValueError("RRF constant cannot be negative.")

    fused = {}

    def add_ranked_results(results, rank_field):
        for rank, result in enumerate(results, start=1):
            # UUID values are returned by SQLAlchemy for item IDs.
            # String conversion makes IDs robust across repository adapters.
            item_id = result.get(id_field)
            if item_id is None:
                continue

            key = str(item_id)

            if key not in fused:
                fused[key] = {
                    **result,
                    "hybrid_score": 0.0,
                    "semantic_rank": None,
                    "lexical_rank": None,
                }

            item = fused[key]
            item[rank_field] = rank
            item["hybrid_score"] += 1.0 / (rrf_k + rank)

            # Prefer non-null metadata and preserve the semantic similarity
            # if the same item appears in both result lists.
            for field, value in result.items():
                if item.get(field) is None and value is not None:
                    item[field] = value

    add_ranked_results(semantic_results, "semantic_rank")
    add_ranked_results(lexical_results, "lexical_rank")

    ranked_results = sorted(
        fused.values(),
        key=lambda item: item["hybrid_score"],
        reverse=True,
    )

    # Normalize the RRF score to a convenient 0..1 range. This is a
    # ranking score, NOT a probability or cosine similarity.
    maximum_possible_score = 2.0 / (rrf_k + 1)

    for hybrid_rank, item in enumerate(ranked_results[:limit], start=1):
        item["hybrid_rank"] = hybrid_rank
        item["relevance_score"] = min(
            item["hybrid_score"] / maximum_possible_score,
            1.0,
        )

    return ranked_results[:limit]


def diversify_items_by_document(
    items,
    limit=50,
    max_per_document=3,
):
    """
    Select high-ranked items round-robin across documents while preventing one
    document from dominating the candidate pool.
    """

    if not items or limit <= 0 or max_per_document <= 0:
        return []

    document_buckets = {}

    for index, item in enumerate(items):
        document_id = item.get("document_id")

        bucket_key = (
            ("document", str(document_id))
            if document_id is not None
            else ("unknown", index)
        )

        document_buckets.setdefault(bucket_key, []).append(item)

    diversified = []
    round_index = 0

    while len(diversified) < limit:
        added_in_round = False

        for document_items in document_buckets.values():
            if round_index < min(
                len(document_items),
                max_per_document,
            ):
                diversified.append(document_items[round_index])
                added_in_round = True

                if len(diversified) >= limit:
                    break

        if not added_in_round:
            break

        round_index += 1

    return diversified


def diversify_chunks_by_document(
    chunks,
    limit=50,
    max_per_document=3,
):
    """Select high-ranked chunks across documents while capping per-document count."""
    return diversify_items_by_document(
        items=chunks,
        limit=limit,
        max_per_document=max_per_document,
    )


def diversify_tables_by_document(
    tables,
    limit=50,
    max_per_document=3,
):
    """Select high-ranked tables across documents while capping per-document count."""
    return diversify_items_by_document(
        items=tables,
        limit=limit,
        max_per_document=max_per_document,
    )


def search_documents(
    query,
    limit=10,
    candidate_limit=None,
):
    """
    Perform hybrid search for text chunks and return the fused ranking.

    Semantic retrieval uses Gemini embeddings and pgvector.
    Lexical retrieval uses PostgreSQL full-text search.
    Reciprocal Rank Fusion combines both ranked candidate lists.
    """

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if limit <= 0:
        raise ValueError("Search limit must be greater than 0.")

    if candidate_limit is None:
        candidate_limit = max(limit * 5, 50)

    if candidate_limit <= 0:
        raise ValueError("Candidate limit must be greater than 0.")

    query_embedding = generate_query_embedding(query)

    semantic_results = semantic_search(
        query_embedding=query_embedding,
        limit=candidate_limit,
    )

    lexical_results = lexical_search(
        query=query,
        limit=candidate_limit,
    )

    return reciprocal_rank_fusion(
        semantic_results=semantic_results,
        lexical_results=lexical_results,
        limit=limit,
    )


def search_document_content(
    query,
    chunk_limit=50,
    table_limit=50,
    candidate_limit=None,
    max_chunks_per_document=3,
    max_tables_per_document=3,
):
    """
    Perform hybrid retrieval across text chunks and structured tables.

    Text chunks:
        semantic search + PostgreSQL lexical search + RRF + evidence filtering.

    Tables:
        semantic table search + lexical table search + RRF.

    This function returns the candidate pools without document diversification.
    Cross-encoder reranking and diversification happen downstream, in that order.

    A single query embedding is reused for semantic chunk and table search.

    Args:
        query: User's search query.
        chunk_limit: Retained for API compatibility and candidate-pool sizing.
        table_limit: Retained for API compatibility and table-pool sizing.
        candidate_limit: Number of candidates requested from each passage
            retrieval method and maximum number of fused passage candidates.
        max_chunks_per_document: Retained for API compatibility; diversification
            is performed after reranking by the document search service.
        max_tables_per_document: Retained for API compatibility; table
            diversification is performed after reranking downstream.

    Returns:
        {
            "chunks": [...],
            "tables": [...]
        }
    """

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if chunk_limit <= 0:
        raise ValueError("Chunk limit must be greater than 0.")

    if table_limit <= 0:
        raise ValueError("Table limit must be greater than 0.")

    if max_chunks_per_document <= 0:
        raise ValueError(
            "Maximum chunks per document must be greater than 0."
        )

    if candidate_limit is None:
        candidate_limit = max(chunk_limit * 5, 50)

    if candidate_limit <= 0:
        raise ValueError("Candidate limit must be greater than 0.")

    # Generate one query embedding and reuse it for both vector searches.
    query_embedding = generate_query_embedding(query)

    # Retrieve semantic passage candidates.
    semantic_chunk_results = semantic_search(
        query_embedding=query_embedding,
        limit=candidate_limit,
    )

    # Retrieve lexical passage candidates independently.
    lexical_chunk_results = lexical_search(
        query=query,
        limit=candidate_limit,
    )

    # Fuse the full candidate pool first. Do not truncate to chunk_limit
    # here, because that would prevent lower-ranked documents from entering
    # the diversified pool.
    fused_chunk_results = reciprocal_rank_fusion(
        semantic_results=semantic_chunk_results,
        lexical_results=lexical_chunk_results,
        limit=candidate_limit,
    )

    # Filter out non-evidentiary sections and low-quality boilerplate before
    # document diversification so they never consume a paper's chunk quota.
    usable_chunk_results = filter_evidence_chunks(fused_chunk_results)

    # Return the full evidence-bearing fused candidate pool. Do not diversify
    # yet: the cross-encoder must first reorder candidates by query relevance.
    chunk_results = usable_chunk_results

    # Retrieve semantic and lexical table candidates and fuse them via RRF.
    # Table diversification also happens downstream, after table reranking.
    table_candidate_limit = max(table_limit * 3, 40)
    semantic_table_results = semantic_table_search(
        query_embedding=query_embedding,
        limit=table_candidate_limit,
    )
    lexical_table_results = lexical_table_search(
        query=query,
        limit=table_candidate_limit,
    )
    table_results = reciprocal_rank_fusion(
        semantic_results=semantic_table_results,
        lexical_results=lexical_table_results,
        limit=table_candidate_limit,
        id_field="table_id",
    )

    return {
        "chunks": chunk_results,
        "tables": table_results,
    }
