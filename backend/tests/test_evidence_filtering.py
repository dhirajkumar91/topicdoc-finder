from database.search_repository import (
    extract_lexical_terms,
    normalize_lexical_query,
    partition_lexical_terms,
)
from search.evidence_filtering import (
    filter_evidence_chunks,
    is_low_quality_chunk,
    is_non_evidentiary_chunk,
)


def test_normalize_lexical_query_collapses_whitespace_and_separators():
    assert normalize_lexical_query("  COVID-19   screen_time / habits\n") == (
        "COVID 19 screen time habits"
    )


def test_extract_lexical_terms_drops_split_numeric_noise_when_alpha_present():
    _, terms = extract_lexical_terms("COVID-19 screen time in medical students")
    assert "covid" in terms
    assert "19" not in terms
    assert "screen" in terms
    assert "time" in terms


def test_partition_lexical_terms_separates_generic_framing_words():
    specific, generic = partition_lexical_terms(
        ["machine", "learning", "applications", "healthcare"]
    )
    assert specific == ["machine", "learning", "healthcare"]
    assert generic == ["applications"]


def test_non_evidentiary_section_filters_authorship_and_ethics():
    assert is_non_evidentiary_chunk({"section_title": "Authorship contribution"})
    assert is_non_evidentiary_chunk({"section_title": "7. Declaration of competing interest"})
    assert is_non_evidentiary_chunk({"section_title": "Ethics statement"})
    assert not is_non_evidentiary_chunk({"section_title": "3. Results and Discussion"})


def test_low_quality_chunk_rejects_noise_and_preserves_short_findings():
    assert is_low_quality_chunk({"content": "pg. 568"})
    assert is_low_quality_chunk({"content": "0.00%\n10.00%\n20.00%\n30.00%\n40.00%"})
    assert is_low_quality_chunk({
        "content": "E-ISSN: 2582-2160 | Website: www.ijfmr.com | Email: editor@ijfmr.com"
    })
    assert is_low_quality_chunk({
        "content": (
            "Daniel Kovac: conceptualization, methodology, software, validation, "
            "formal analysis, visualization, writing – review & editing."
        )
    })

    short_finding = {
        "section_title": "Results",
        "content": (
            "wav2vec2-BASE. These results suggest that DistilALHuBERT maintains "
            "a modest but consistent advantage across datasets."
        ),
    }
    assert not is_low_quality_chunk(short_finding)
    assert filter_evidence_chunks([short_finding]) == [short_finding]
