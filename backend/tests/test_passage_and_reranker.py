from search.cross_encoder_reranker import (
    _build_document_text,
    _build_passage_text,
    _build_table_text,
)
from search.document_search_service import get_original_passages


def test_build_passage_text_dehyphenates_and_bounds_length():
    candidate = {
        "title": "Cross-Lingual Dysarthria Study",
        "parent_section_title": "Methods",
        "section_title": "Methods",
        "content": "We evaluate multi-\nlingual speech representations. " + ("word " * 500),
    }
    text = _build_passage_text(candidate)
    assert "multilingual speech" in text
    assert text.count("Methods") == 1  # deduplicates identical section & parent_section
    assert len(text) < 1900


def test_build_table_text_strips_duplicate_metadata_and_handles_list_footnotes():
    candidate = {
        "title": "Parkinson Biomarkers",
        "section_title": "Results",
        "table_title": "Classification Accuracy",
        "column_headers": ["Model", "ACC (%)"],
        "table_text": (
            "Table title: Classification Accuracy\n"
            "Section: Results\n"
            "Extraction method: pymupdf_find_tables\n"
            "Column headers: Model | ACC (%)\n"
            "Table data:\n"
            "XGBoost | [empty] | 88.5%\n"
        ),
        "footnotes": ["MCC denotes Matthews correlation coefficient."],
    }
    text = _build_table_text(candidate)
    assert text.count("Table title: Classification Accuracy") == 1
    assert "Extraction method" not in text
    assert "[empty]" not in text
    assert "XGBoost | 88.5%" in text
    assert "Matthews correlation coefficient" in text


def test_build_document_text_uses_abstract_or_fallback():
    with_abs = _build_document_text({
        "title": "Healthcare ML",
        "abstract": "We apply deep learning to clinical triage.",
    })
    assert "Paper title: Healthcare ML" in with_abs
    assert "Abstract: We apply deep learning to clinical triage." in with_abs

    with_fallback = _build_document_text({
        "title": "Speech Biomarkers",
        "abstract": "",
        "summary_fallback": "Motor speech disorders are early markers.",
    })
    assert "Abstract: Motor speech disorders are early markers." in with_fallback


def test_get_original_passages_deduplicates_overlaps_and_drops_tiny_fragments():
    page_text = (
        "Tiny\n"
        + ("A" * 100) + " first substantive scientific finding in paragraph one.\n"
        + ("B" * 100) + " second distinct scientific finding in paragraph two.\n"
    )
    original_pages = {("doc-1", 1): {"page_number": 1, "content": page_text}}

    # Simulate two adjacent overlapping chunks and a tiny table-split fragment.
    chunks = [
        {
            "chunk_id": "c1",
            "document_id": "doc-1",
            "chunk_index": 1,
            "page_start": 1,
            "page_end": 1,
            "reranker_score": 4.0,
            "source_spans": [
                {"page_number": 1, "page_text_start": 0, "page_text_end": 4},
                {"page_number": 1, "page_text_start": 10, "page_text_end": 160},
            ],
        },
        {
            "chunk_id": "c2",
            "document_id": "doc-1",
            "chunk_index": 2,
            "page_start": 1,
            "page_end": 1,
            "reranker_score": 2.0,
            "source_spans": [
                {"page_number": 1, "page_text_start": 20, "page_text_end": 170},
            ],
        },
        {
            "chunk_id": "c3",
            "document_id": "doc-1",
            "chunk_index": 3,
            "page_start": 1,
            "page_end": 1,
            "reranker_score": 1.0,
            "source_spans": [
                {"page_number": 1, "page_text_start": 170, "page_text_end": len(page_text)},
            ],
        },
    ]

    passages = get_original_passages(chunks, original_pages)
    # c1 keeps only the long substantive range (not "Tiny"),
    # c2 is deduplicated because it heavily overlaps c1,
    # c3 is kept as a distinct passage.
    chunk_ids = [p["chunk_id"] for p in passages]
    assert chunk_ids == ["c1", "c3"]
    assert passages[0]["content"] == page_text[10:160]
