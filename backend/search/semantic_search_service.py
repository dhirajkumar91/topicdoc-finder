from embeddings.embedding_service import generate_query_embedding

from database.search_repository import (
    lexical_search,
    semantic_search,
    semantic_table_search,
)


RRF_K = 60


def reciprocal_rank_fusion(
    semantic_results,
    lexical_results,
    limit=50,
    rrf_k=RRF_K,
):
    """
    Combine semantic and lexical chunk results using Reciprocal Rank Fusion.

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
            # UUID values are returned by SQLAlchemy for chunk_id.
            # String conversion makes IDs robust across repository adapters.
            chunk_id = result.get("chunk_id")
            if chunk_id is None:
                continue

            key = str(chunk_id)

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
            # if the same chunk appears in both result lists.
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
):
    """
    Perform hybrid retrieval across text chunks and semantic table search.

    Text chunks:
        semantic search + PostgreSQL lexical search + RRF.

    Tables:
        Existing semantic table search, unchanged for this implementation.

    A single query embedding is reused for semantic chunk and table search.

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

    # Fuse semantic and lexical rankings without mixing their raw scores.
    chunk_results = reciprocal_rank_fusion(
        semantic_results=semantic_chunk_results,
        lexical_results=lexical_chunk_results,
        limit=chunk_limit,
    )

    # Preserve the existing semantic table retrieval pipeline.
    table_results = semantic_table_search(
        query_embedding=query_embedding,
        limit=table_limit,
    )

    return {
        "chunks": chunk_results,
        "tables": table_results,
    }
