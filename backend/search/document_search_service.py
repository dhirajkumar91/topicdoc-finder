from collections import defaultdict
from pathlib import Path
import re

from search.semantic_search_service import search_document_content
from search.cross_encoder_reranker import rerank_chunks, rerank_tables
from database.search_repository import get_original_pages_for_chunks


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


def _valid_offset(value):
    """Return True for integer offsets, excluding booleans."""

    return isinstance(value, int) and not isinstance(value, bool)


def _merge_page_ranges(source_spans):
    """
    Merge overlapping or closely adjacent source ranges on the same page.

    A gap of up to two characters is allowed to preserve normal line breaks
    and blank-line separators between consecutive paragraph lines.

    Larger gaps remain separate, including gaps caused by excluded tables.
    """
    ranges_by_page = defaultdict(list)

    for span in source_spans or []:
        if not isinstance(span, dict):
            continue

        page_number = span.get("page_number")
        page_start = span.get("page_text_start")
        page_end = span.get("page_text_end")

        if not _valid_offset(page_number) or page_number <= 0:
            continue

        if (
            not _valid_offset(page_start)
            or not _valid_offset(page_end)
            or page_start < 0
            or page_end <= page_start
        ):
            continue

        ranges_by_page[page_number].append(
            (page_start, page_end)
        )

    merged_ranges = []

    for page_number, ranges in ranges_by_page.items():
        ranges.sort(key=lambda item: (item[0], item[1]))

        current_start = None
        current_end = None

        for start, end in ranges:
            if current_start is None:
                current_start, current_end = start, end
                continue

            # Merge overlapping ranges and ranges separated by
            # normal PDF line breaks.
            if start - current_end <= 2:
                current_end = max(current_end, end)
            else:
                merged_ranges.append(
                    (page_number, current_start, current_end)
                )

                current_start, current_end = start, end

        if current_start is not None:
            merged_ranges.append(
                (page_number, current_start, current_end)
            )

    return sorted(
        merged_ranges,
        key=lambda item: (item[0], item[1]),
    )

def _normalize_bbox(box):
    """Normalize a PDF bounding box into x0/y0/x1/y1 coordinates."""

    if not isinstance(box, dict):
        return None

    keys = ("x0", "y0", "x1", "y1")
    if not all(key in box for key in keys):
        return None

    try:
        normalized = {key: float(box[key]) for key in keys}
    except (TypeError, ValueError):
        return None

    if (
        normalized["x1"] <= normalized["x0"]
        or normalized["y1"] <= normalized["y0"]
    ):
        return None

    return normalized


def _table_regions_by_page(tables):
    """Collect table bounding boxes, grouped by their source PDF page."""

    regions = defaultdict(list)

    for table in tables or []:
        fragments = table.get("page_fragments") or []

        if fragments:
            for fragment in fragments:
                if not isinstance(fragment, dict):
                    continue

                page_number = fragment.get(
                    "page_number",
                    table.get("page_number", table.get("page_start")),
                )
                coordinates = _normalize_bbox(
                    fragment.get("coordinates")
                )

                if coordinates and _valid_offset(page_number):
                    regions[page_number].append(coordinates)

        else:
            page_number = table.get(
                "page_number",
                table.get("page_start"),
            )
            coordinates = _normalize_bbox(table.get("coordinates"))

            if coordinates and _valid_offset(page_number):
                regions[page_number].append(coordinates)

    return regions


def _bbox_intersection_ratio(first, second):
    """Return the fraction of the first box covered by the second box."""

    first = _normalize_bbox(first)
    second = _normalize_bbox(second)

    if not first or not second:
        return 0.0

    intersection_width = max(
        0.0,
        min(first["x1"], second["x1"])
        - max(first["x0"], second["x0"]),
    )
    intersection_height = max(
        0.0,
        min(first["y1"], second["y1"])
        - max(first["y0"], second["y0"]),
    )

    intersection_area = intersection_width * intersection_height
    first_area = (
        (first["x1"] - first["x0"])
        * (first["y1"] - first["y0"])
    )

    return intersection_area / first_area if first_area else 0.0


def _overlaps_table_region(span, table_regions, page_content):
    """Determine whether a source line belongs to a returned table region."""

    coordinates = (
        span.get("coordinates")
        or span.get("bbox")
    )
    if not _normalize_bbox(coordinates):
        return False

    page_start = span.get("page_text_start")
    page_end = span.get("page_text_end")

    if (
        not _valid_offset(page_start)
        or not _valid_offset(page_end)
        or page_start < 0
        or page_end <= page_start
        or page_end > len(page_content)
    ):
        return False

    line_text = page_content[page_start:page_end].strip()
    line_box = _normalize_bbox(coordinates)

    for table_box in table_regions:
        # Table body/header text should substantially overlap the table grid.
        if _bbox_intersection_ratio(line_box, table_box) >= 0.35:
            return True

        # Captions are commonly placed immediately above the table grid.
        # Remove only a clearly identified table-caption line, not arbitrary
        # nearby prose.
        caption_match = re.match(
            r"^\s*Table\s+\d+\b",
            line_text,
            flags=re.IGNORECASE,
        )

        if caption_match:
            horizontal_overlap = (
                min(line_box["x1"], table_box["x1"])
                - max(line_box["x0"], table_box["x0"])
            )
            caption_gap = table_box["y0"] - line_box["y1"]

            if (
                horizontal_overlap > 0
                and -2 <= caption_gap <= 48
            ):
                return True

    return False


def _subtract_ranges(start, end, excluded_ranges):
    """Subtract excluded character ranges from one original page range."""

    clipped = sorted(
        (
            max(start, excluded_start),
            min(end, excluded_end),
        )
        for excluded_start, excluded_end in excluded_ranges
        if excluded_start < end and excluded_end > start
    )

    remaining = []
    cursor = start

    for excluded_start, excluded_end in clipped:
        if excluded_start > cursor:
            remaining.append((cursor, excluded_start))

        cursor = max(cursor, excluded_end)

    if cursor < end:
        remaining.append((cursor, end))

    # Adjacent remaining lines are combined; table gaps stay separate.
    merged = []
    for range_start, range_end in remaining:
        if merged and range_start - merged[-1][1] <= 2:
            merged[-1] = (merged[-1][0], range_end)
        else:
            merged.append((range_start, range_end))

    return merged



def _classify_passage_line(line):
    """Classify a display line without changing the underlying PDF text."""

    value = line.strip()
    if not value:
        return "blank"

    # Common academic headings and numbered section headings.
    heading_patterns = (
        r"^(?:\d+(?:\.\d+)*\.?\s+)?"
        r"(?:abstract|introduction|background|literature review|"
        r"related work|method(?:ology|s)?|materials and methods|"
        r"data collection|data analysis|results?|findings|discussion|"
        r"conclusion|conclusions|limitations|future work|references|"
        r"acknowledg(?:e)?ments)\s*:?$"
    )
    if re.match(heading_patterns, value, flags=re.IGNORECASE):
        return "heading"

    if re.match(r"^\d+(?:\.\d+){0,4}\.?\s+[A-Z].{0,100}$", value):
        return "heading"

    # Bullet and numbered-list markers.
    if re.match(r"^(?:[•●▪◦‣▪*-]|\(?\d{1,3}[.)]|[a-zA-Z][.)])\s+", value):
        return "list_item"

    # Label-like metadata is separated visually, not discarded.
    if re.search(
        r"(?:\bdoi\s*:|https?://doi\.org/|\bcopyright\b|"
        r"©\s*\d{4}|\bissn\s*:|\be-issn\s*:)",
        value,
        flags=re.IGNORECASE,
    ):
        return "metadata"

    return "paragraph"


def _build_passage_blocks(content, source_start=0):
    """
    Create display-oriented blocks while preserving the exact original content.

    Block text is a presentation representation. The `content` field on the
    passage remains the untouched canonical PDF substring.
    """

    if not isinstance(content, str) or not content:
        return []

    lines = content.splitlines(keepends=True)
    if not lines:
        lines = [content]

    blocks = []
    paragraph_lines = []
    paragraph_start = None
    paragraph_end = None

    def flush_paragraph():
        nonlocal paragraph_lines, paragraph_start, paragraph_end
        if paragraph_lines:
            text = " ".join(
                part.strip() for part in paragraph_lines if part.strip()
            ).strip()
            if text:
                blocks.append({
                    "type": "paragraph",
                    "text": text,
                    "source_start": source_start + paragraph_start,
                    "source_end": source_start + paragraph_end,
                })
        paragraph_lines = []
        paragraph_start = None
        paragraph_end = None

    cursor = 0
    for raw_line in lines:
        line_start = cursor
        cursor += len(raw_line)
        line_end = cursor
        line = raw_line.rstrip("\r\n")
        kind = _classify_passage_line(line)

        if kind == "blank":
            flush_paragraph()
            continue

        if kind == "paragraph":
            if paragraph_start is None:
                paragraph_start = line_start
            paragraph_lines.append(line)
            paragraph_end = line_end
            continue

        flush_paragraph()
        blocks.append({
            "type": kind,
            "text": line.strip(),
            "source_start": source_start + line_start,
            "source_end": source_start + line_end,
        })

    flush_paragraph()
    return blocks



# These sections can contain matching words without providing research evidence.
# They are excluded from passage reranking and document qualification.
_NON_EVIDENTIARY_SECTION_PATTERNS = (
    r"references?",
    r"bibliograph(?:y|ies)",
    r"acknowledg(?:e)?ments?",
    r"author contributions?",
    r"conflicts? of interest",
    r"competing interests?",
    r"funding(?: information)?",
    r"data availability",
    r"ethics(?: statement| approval)?",
    r"declarations?",
)



def _normalize_section_label(value):
    """Normalize a section heading for reliable section-type checks."""

    if not isinstance(value, str):
        return ""

    normalized = value.strip().lower()
    normalized = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s*", "", normalized)
    normalized = re.sub(r"[\s:.\-–—]+$", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def _is_non_evidentiary_chunk(chunk):
    """Return True when a chunk belongs to references or administrative matter."""

    section_values = (
        chunk.get("section_title"),
        chunk.get("parent_section_title"),
    )

    for value in section_values:
        heading = _normalize_section_label(value)
        if not heading:
            continue

        if any(
            re.match(rf"^{pattern}(?:\b|$)", heading, flags=re.IGNORECASE)
            for pattern in _NON_EVIDENTIARY_SECTION_PATTERNS
        ):
            return True

    return False


def _filter_evidence_chunks(chunks):
    """Remove non-evidentiary sections before cross-encoder reranking."""

    return [
        chunk
        for chunk in chunks
        if isinstance(chunk, dict) and not _is_non_evidentiary_chunk(chunk)
    ]


def _document_reranker_score(chunks):
    """
    Aggregate the strongest passage evidence from a document.

    The best passage remains important, but it cannot determine the entire
    document ranking by itself. The mean of up to the three strongest passage
    scores contributes as supporting evidence.

    This is a ranking score, not a probability or a relevance threshold.
    """
    scores = sorted(
        (
            float(chunk["reranker_score"])
            for chunk in chunks
            if isinstance(chunk.get("reranker_score"), (int, float))
            and not isinstance(chunk.get("reranker_score"), bool)
        ),
        reverse=True,
    )

    if not scores:
        return None

    strongest = scores[0]
    supporting_scores = scores[:3]
    supporting_mean = sum(supporting_scores) / len(supporting_scores)

    return (0.6 * strongest) + (0.4 * supporting_mean)



def _chunk_rank_score(chunk):
    """
    Return the score used to order hybrid-retrieved chunks.

    RRF hybrid_score is preferred because it combines semantic and lexical
    rankings. Fallbacks preserve compatibility with older semantic-only
    results and legacy chunks.
    """

    for field in ("reranker_score", "hybrid_score", "relevance_score", "similarity_score"):
        value = chunk.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)

    return 0.0


def _passage_ranking_fields(chunk):
    """Return ranking metadata while keeping cosine similarity distinct."""

    return {
        "similarity_score": chunk.get("similarity_score"),
        "hybrid_score": chunk.get("hybrid_score"),
        "relevance_score": chunk.get("relevance_score"),
        "hybrid_rank": chunk.get("hybrid_rank"),
        "semantic_rank": chunk.get("semantic_rank"),
        "lexical_rank": chunk.get("lexical_rank"),
        "reranker_score": chunk.get("reranker_score"),
        "reranker_rank": chunk.get("reranker_rank"),
        "ranking_stage": chunk.get("ranking_stage"),
    }


def get_original_passages(chunks, original_pages, document_tables=None):
    """Return original PDF passages while excluding separately displayed tables.

    Semantic chunks determine relevance only. Displayed text is always sliced
    from DocumentPage.original_text using source offsets.

    For pages with source-aware line coordinates, lines inside a returned
    table's PDF bounding box (and its immediately preceding table caption)
    are excluded from passage display. The canonical original page text is
    never modified.

    Legacy chunks without source spans retain the page-level fallback and are
    explicitly marked as imprecise.
    """

    passages_by_source = {}
    table_regions = _table_regions_by_page(document_tables or [])

    for chunk in chunks:
        document_id = chunk["document_id"]
        source_spans = chunk.get("source_spans") or []
        merged_ranges = _merge_page_ranges(source_spans)

        # Compatibility for chunks created before source_spans was added.
        if not merged_ranges:
            page_start = chunk.get("page_start")
            page_end = chunk.get("page_end")

            if (
                _valid_offset(page_start)
                and _valid_offset(page_end)
                and page_start > 0
                and page_end >= page_start
            ):
                for page_number in range(page_start, page_end + 1):
                    page_key = (document_id, page_number)
                    page = original_pages.get(page_key)

                    if not page or not page.get("content"):
                        continue

                    page_content = page["content"]
                    passage = {
                        "chunk_id": str(chunk["chunk_id"]),
                        "chunk_index": chunk["chunk_index"],
                        "section_chunk_index": chunk.get(
                            "section_chunk_index"
                        ),
                        "page_number": page_number,
                        "page_start": page_number,
                        "page_end": page_number,
                        "content": page_content,
                        "blocks": _build_passage_blocks(page_content, 0),
                        "source_start": 0,
                        "source_end": len(page_content),
                        "source_precision": "page",
                        "source_spans": [],
                        "similarity_score": chunk.get("similarity_score"),
                        **_passage_ranking_fields(chunk),
                        "section_title": chunk.get("section_title"),
                        "parent_section_title": chunk.get(
                            "parent_section_title"
                        ),
                    }

                    source_key = (
                        document_id,
                        page_number,
                        0,
                        len(page_content),
                    )
                    existing = passages_by_source.get(source_key)

                    if (
                        existing is None
                        or _chunk_rank_score(chunk)
                        > _chunk_rank_score(existing)
                    ):
                        passages_by_source[source_key] = passage

            continue

        for page_number, page_start, page_end in merged_ranges:
            page_key = (document_id, page_number)
            page = original_pages.get(page_key)

            if not page:
                continue

            page_content = page.get("content")

            if not isinstance(page_content, str):
                continue

            if page_start < 0 or page_end > len(page_content):
                continue

            page_spans = [
                span
                for span in source_spans
                if (
                    isinstance(span, dict)
                    and span.get("page_number") == page_number
                    and _valid_offset(span.get("page_text_start"))
                    and _valid_offset(span.get("page_text_end"))
                    and span["page_text_start"] < page_end
                    and span["page_text_end"] > page_start
                )
            ]

            excluded_ranges = []
            for span in page_spans:
                if _overlaps_table_region(
                    span,
                    table_regions.get(page_number, []),
                    page_content,
                ):
                    excluded_ranges.append(
                        (
                            span["page_text_start"],
                            span["page_text_end"],
                        )
                    )

            visible_ranges = _subtract_ranges(
                page_start,
                page_end,
                excluded_ranges,
            )

            for visible_start, visible_end in visible_ranges:
                passage_content = page_content[
                    visible_start:visible_end
                ]

                if not passage_content.strip():
                    continue

                passage_source_spans = [
                    span
                    for span in page_spans
                    if (
                        span["page_text_start"] < visible_end
                        and span["page_text_end"] > visible_start
                        and not _overlaps_table_region(
                            span,
                            table_regions.get(page_number, []),
                            page_content,
                        )
                    )
                ]

                passage = {
                    "chunk_id": str(chunk["chunk_id"]),
                    "chunk_index": chunk["chunk_index"],
                    "section_chunk_index": chunk.get(
                        "section_chunk_index"
                    ),
                    "page_number": page_number,
                    "page_start": page_number,
                    "page_end": page_number,
                    "content": passage_content,
                    "blocks": _build_passage_blocks(passage_content, visible_start),
                    "source_start": visible_start,
                    "source_end": visible_end,
                    "source_precision": "exact",
                    "source_spans": passage_source_spans,
                    "similarity_score": chunk.get("similarity_score"),
                    **_passage_ranking_fields(chunk),
                    "section_title": chunk.get("section_title"),
                    "parent_section_title": chunk.get(
                        "parent_section_title"
                    ),
                }

                source_key = (
                    document_id,
                    page_number,
                    visible_start,
                    visible_end,
                )
                existing = passages_by_source.get(source_key)

                if (
                    existing is None
                    or _chunk_rank_score(chunk)
                    > _chunk_rank_score(existing)
                ):
                    passages_by_source[source_key] = passage

    return sorted(
        passages_by_source.values(),
        key=lambda passage: (
            passage.get("reranker_score")
            if passage.get("reranker_score") is not None
            else passage.get("hybrid_score")
            if passage.get("hybrid_score") is not None
            else passage.get("relevance_score")
            if passage.get("relevance_score") is not None
            else passage.get("similarity_score") or 0.0
        ),
        reverse=True,
    )


def search_research_papers(
    query,
    limit=10,
    chunk_pool_size=50,
    passages_per_document=2,
    table_pool_size=50,
    tables_per_document=2,
):
    """Search document passages and tables independently.

    Semantic chunks identify source ranges; multiple reranked passages contribute to document ranking.
    Original PDF page records provide displayed passage content.
    Structured table records provide supporting tables.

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
        raise ValueError(
            "Passages per document must be greater than 0."
        )

    if table_pool_size <= 0:
        raise ValueError("Table pool size must be greater than 0.")

    if tables_per_document <= 0:
        raise ValueError(
            "Tables per document must be greater than 0."
        )

    # Retrieve semantic chunks and tables independently.
    search_results = search_document_content(
        query=query.strip(),
        chunk_limit=chunk_pool_size,
        table_limit=table_pool_size,
    )

    chunk_results = search_results.get("chunks", [])
    # References and administrative sections must not qualify a paper merely
    # because they repeat query terms.
    chunk_results = _filter_evidence_chunks(chunk_results)

    # RRF has already combined semantic and lexical retrieval. Rerank only
    # the top 50 fused evidence-bearing passage candidates; tables remain
    # on their independent retrieval path.
    chunk_results = rerank_chunks(
        query=query.strip(),
        candidates=chunk_results,
        top_k=50,
    )
    table_results = search_results.get("tables", [])
    # Tables have a separate relevance path: evaluate their paper context,
    # section, title, and structured table text against the user's query.
    table_results = rerank_tables(
        query=query.strip(),
        candidates=table_results,
        top_k=50,
    )

    # Retrieve canonical original PDF pages corresponding to matched chunks.
    original_pages = get_original_pages_for_chunks(chunk_results)

    # Group chunks by document.
    grouped_documents = defaultdict(list)

    for chunk in chunk_results:
        grouped_documents[chunk["document_id"]].append(chunk)

    # Group tables by document.
    grouped_tables = defaultdict(list)

    for table in table_results:
        grouped_tables[table["document_id"]].append(table)


    document_results = []

    for document_id, chunks in grouped_documents.items():
        chunks.sort(
            key=_chunk_rank_score,
            reverse=True,
        )

        best_chunk = chunks[0]

        document_tables = grouped_tables.get(document_id, [])

        document_tables.sort(
            key=lambda table: table.get("table_reranker_score", float("-inf")),
            reverse=True,
        )

        # Exclude source lines belonging to these structured tables from the
        # passage display, without changing DocumentPage.original_text.
        original_passages = get_original_passages(
            chunks,
            original_pages,
            document_tables=document_tables,
        )

        document_relevance_score = _document_reranker_score(chunks)

        document_result = {
            "document_id": str(document_id),
            # Aggregated from multiple top passages; this is a ranking score,
            # not a calibrated probability.
            "document_relevance_score": document_relevance_score,
            "title": get_fallback_title(best_chunk),
            "abstract": best_chunk.get("abstract"),
            "authors": best_chunk.get("authors") or [],
            "published_date": best_chunk.get("published_date"),
            "source_name": normalize_source_name(
                best_chunk.get("source_name")
            ),
            "source_url": best_chunk.get("source_url"),
            "pdf_url": best_chunk.get("pdf_url"),
            "file_path": best_chunk.get("file_path"),
            # Keep the legacy similarity field for API compatibility. For a
            # lexical-only match, fall back to the normalized hybrid score.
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
            "relevant_passages": original_passages[
                :passages_per_document
            ],
            "relevant_tables": document_tables[
                :tables_per_document
            ],
        }

        document_results.append(document_result)

    # Rank documents using evidence aggregated from their strongest passages.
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

    # Keep table results independently ranked by cross-encoder evidence.
    relevant_tables = sorted(
        table_results,
        key=lambda table: table.get("table_reranker_score", float("-inf")),
        reverse=True,
    )

    return {
        "results": document_results[:limit],
        "relevant_tables": relevant_tables,
    }
