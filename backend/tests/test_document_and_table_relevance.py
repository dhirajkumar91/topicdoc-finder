from unittest.mock import patch

from api.routes.search import search_endpoint
from api.schemas.search import SearchRequest, SearchResponse
from search.document_search_service import (
    _document_reranker_score,
    _is_relevant_document,
    _is_relevant_table,
    search_research_papers,
)


def test_document_scoring_penalizes_single_chunk_and_rewards_header_and_semantics():
    single_chunk = [{"reranker_score": -3.0, "semantic_rank": 1, "similarity_score": 0.72}]
    multi_chunk = [
        {"reranker_score": -3.0, "semantic_rank": 1, "similarity_score": 0.72},
        {"reranker_score": -3.0, "semantic_rank": 2, "similarity_score": 0.70},
    ]
    assert _document_reranker_score(multi_chunk, header_score=-3.0, best_semantic_similarity=0.72) > (
        _document_reranker_score(single_chunk, header_score=-3.0, best_semantic_similarity=0.72)
    )


def test_relevance_gate_rejects_unrelated_and_preserves_paraphrase_matches():
    # Negative / unrelated paper
    assert not _is_relevant_document(
        document_score=-8.36,
        passage_score=-9.05,
        header_score=-9.90,
        best_sem_sim=0.654,
    )
    # Lexical-only off-topic paper (MoE LLMs on healthcare query)
    assert not _is_relevant_document(
        document_score=-7.16,
        passage_score=-3.89,
        header_score=-11.16,
        best_sem_sim=0.639,
        best_chunk_sem_sim=0.0,
    )
    # Conceptual/synonym match with high semantic similarity
    assert _is_relevant_document(
        document_score=-6.62,
        passage_score=-10.63,
        header_score=-10.92,
        best_sem_sim=0.807,
    )
    # Moderate header + semantic corroboration
    assert _is_relevant_document(
        document_score=-7.37,
        passage_score=-8.43,
        header_score=-7.54,
        best_sem_sim=0.633,
    )


def test_table_filter_requires_qualified_parent_doc_and_relevance():
    qualified = {"doc-rel"}
    assert not _is_relevant_table(
        {"document_id": "doc-unrel", "table_reranker_score": 4.8, "similarity_score": 0.70},
        qualified,
    )
    assert not _is_relevant_table(
        {"document_id": "doc-rel", "table_reranker_score": -10.8, "similarity_score": 0.58},
        qualified,
    )
    assert _is_relevant_table(
        {"document_id": "doc-rel", "table_reranker_score": 2.5, "similarity_score": 0.75},
        qualified,
    )


@patch("search.document_search_service.get_document_summary_fallbacks")
@patch("search.document_search_service.get_original_pages_for_chunks")
@patch("search.document_search_service.rerank_documents")
@patch("search.document_search_service.rerank_tables")
@patch("search.document_search_service.rerank_chunks")
@patch("search.document_search_service.search_document_content")
def test_search_research_papers_and_api_schema_compatibility(
    mock_search_content,
    mock_rerank_chunks,
    mock_rerank_tables,
    mock_rerank_docs,
    mock_get_pages,
    mock_get_fallbacks,
):
    chunk_text = (
        "Deep convolutional neural networks classify dysarthric speech biomarkers "
        "in Parkinson's disease patients with high sensitivity."
    )
    mock_search_content.return_value = {
        "chunks": [
            {
                "chunk_id": "c1",
                "document_id": "doc-rel",
                "chunk_index": 1,
                "section_chunk_index": 1,
                "section_title": "Results",
                "parent_section_title": None,
                "page_start": 1,
                "page_end": 1,
                "content": chunk_text,
                "character_count": len(chunk_text),
                "source_spans": [
                    {
                        "page_number": 1,
                        "page_text_start": 0,
                        "page_text_end": len(chunk_text),
                    }
                ],
                "title": "Parkinson's Dysarthria Detection",
                "abstract": "Machine learning for clinical speech biomarkers.",
                "authors": ["A. Researcher"],
                "published_date": None,
                "source_name": "openalex",
                "source_url": "https://example.com/p",
                "pdf_url": "https://example.com/p.pdf",
                "file_path": "/secret/local/path.pdf",
                "original_filename": "p.pdf",
                "similarity_score": 0.85,
                "semantic_rank": 1,
                "lexical_rank": 1,
                "hybrid_score": 0.032,
                "relevance_score": 0.98,
                "hybrid_rank": 1,
            },
            {
                "chunk_id": "c2",
                "document_id": "doc-irr",
                "chunk_index": 1,
                "section_chunk_index": 1,
                "section_title": "Introduction",
                "parent_section_title": None,
                "page_start": 1,
                "page_end": 1,
                "content": "Customer satisfaction towards SUV automobiles in survey data.",
                "character_count": 62,
                "source_spans": [
                    {"page_number": 1, "page_text_start": 0, "page_text_end": 62}
                ],
                "title": "Automobile Survey",
                "abstract": "Survey of car owners.",
                "authors": [],
                "published_date": None,
                "source_name": "openalex",
                "source_url": None,
                "pdf_url": "https://example.com/car.pdf",
                "file_path": "/secret/car.pdf",
                "original_filename": "car.pdf",
                "similarity_score": 0.55,
                "semantic_rank": 90,
                "lexical_rank": None,
                "hybrid_score": 0.006,
                "relevance_score": 0.18,
                "hybrid_rank": 20,
            },
        ],
        "tables": [
            {
                "table_id": "t1",
                "document_id": "doc-rel",
                "table_index": 1,
                "table_number": 1,
                "table_title": "Classification Accuracy",
                "section_title": "Results",
                "parent_section_title": None,
                "page_start": 2,
                "page_end": 2,
                "column_headers": ["Model", "ACC"],
                "table_data": [["XGBoost", "91%"]],
                "raw_table_data": [["XGBoost", "91%"]],
                "table_text": "XGBoost | 91%",
                "footnotes": [],
                "page_fragments": [],
                "coordinates": None,
                "title": "Parkinson's Dysarthria Detection",
                "source_name": "openalex",
                "source_url": "https://example.com/p",
                "pdf_url": "https://example.com/p.pdf",
                "file_path": "/secret/local/path.pdf",
                "similarity_score": 0.80,
            },
            {
                "table_id": "t2",
                "document_id": "doc-orphan",
                "table_index": 1,
                "table_number": 1,
                "table_title": "Eyesight Variables",
                "section_title": "Results",
                "parent_section_title": None,
                "page_start": 1,
                "page_end": 1,
                "column_headers": ["Var", "Mean"],
                "table_data": [["Exercise", "1h"]],
                "raw_table_data": [["Exercise", "1h"]],
                "table_text": "Exercise | 1h",
                "footnotes": [],
                "page_fragments": [],
                "coordinates": None,
                "title": "Teenage Eyesight",
                "source_name": "openalex",
                "source_url": None,
                "pdf_url": "https://example.com/eye.pdf",
                "file_path": "/secret/eye.pdf",
                "similarity_score": 0.68,
            },
        ],
    }
    mock_rerank_chunks.return_value = [
        {**mock_search_content.return_value["chunks"][0], "reranker_score": 5.0, "reranker_rank": 1, "ranking_stage": "cross_encoder"},
        {**mock_search_content.return_value["chunks"][1], "reranker_score": -10.5, "reranker_rank": 2, "ranking_stage": "cross_encoder"},
    ]
    mock_rerank_tables.return_value = [
        {**mock_search_content.return_value["tables"][0], "table_reranker_score": 4.2, "table_reranker_rank": 1, "ranking_stage": "table_cross_encoder"},
        {**mock_search_content.return_value["tables"][1], "table_reranker_score": 3.5, "table_reranker_rank": 2, "ranking_stage": "table_cross_encoder"},
    ]
    mock_rerank_docs.return_value = [
        {"document_id": "doc-rel", "document_header_reranker_score": 4.8},
        {"document_id": "doc-irr", "document_header_reranker_score": -11.0},
    ]
    mock_get_pages.return_value = {
        ("doc-rel", 1): {"page_number": 1, "content": chunk_text},
        ("doc-irr", 1): {"page_number": 1, "content": "Customer satisfaction towards SUV automobiles in survey data."},
    }
    mock_get_fallbacks.return_value = {}

    res = search_research_papers("machine learning healthcare")
    assert len(res["results"]) == 1
    assert res["results"][0]["document_id"] == "doc-rel"
    assert [t["table_id"] for t in res["relevant_tables"]] == ["t1"]

    with patch("api.routes.search.search_research_papers", return_value=res):
        api_payload = search_endpoint(SearchRequest(query="machine learning healthcare", limit=10))
        validated = SearchResponse.model_validate(api_payload)
        assert validated.total_results == 1
        assert validated.total_tables == 1
        assert "file_path" not in api_payload["results"][0]
        assert "raw_table_data" not in api_payload["relevant_tables"][0]
