from collections import defaultdict
from pathlib import Path
import re

from search.semantic_search_service import search_document_content
from search.cross_encoder_reranker import (
    rerank_chunks,
    rerank_documents,
    rerank_tables,
)
from search.evidence_filtering import (
    NON_EVIDENTIARY_SECTION_PATTERNS as _NON_EVIDENTIARY_SECTION_PATTERNS,
    filter_evidence_chunks as _filter_evidence_chunks,
    is_non_evidentiary_chunk as _is_non_evidentiary_chunk,
    normalize_section_label as _normalize_section_label,
)
from database.search_repository import (
    get_document_summary_fallbacks,
    get_original_pages_for_chunks,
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



def _document_reranker_score(
    chunks,
    header_score=None,
    best_semantic_similarity=0.0,
):
    """
    Compute a document-level relevance score combining:
    1. Multi-passage cross-encoder evidence (with single-chunk uncertainty penalty)
    2. Title + abstract cross-encoder alignment
    3. Strong conceptual semantic reinforcement when embeddings align closely

    This is a ranking score, not a probability.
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
    passage_score = (0.6 * strongest) + (0.4 * supporting_mean)

    # A single weak/moderate chunk should not rank equal to multiple
    # independent supporting passages from the same paper.
    if len(scores) == 1 and strongest < 2.0:
        passage_score -= 1.0

    if (
        isinstance(header_score, (int, float))
        and not isinstance(header_score, bool)
    ):
        base_score = (0.55 * passage_score) + (0.45 * float(header_score))
    else:
        base_score = passage_score

    sem_sim = (
        float(best_semantic_similarity)
        if isinstance(best_semantic_similarity, (int, float))
        and not isinstance(best_semantic_similarity, bool)
        else 0.0
    )
    semantic_bonus = max(0.0, sem_sim - 0.60) * 20.0
    return base_score + semantic_bonus


def _best_semantic_similarity(chunks):
    """Return the highest semantic-search cosine similarity among a paper's chunks."""
    sims = [
        float(chunk["similarity_score"])
        for chunk in chunks
        if chunk.get("semantic_rank") is not None
        and isinstance(chunk.get("similarity_score"), (int, float))
        and not isinstance(chunk.get("similarity_score"), bool)
    ]
    return max(sims) if sims else 0.0


def _best_chunk_semantic_similarity(chunks):
    """Return the cosine similarity of the highest-reranked chunk, if semantic."""
    if not chunks:
        return 0.0
    top_chunk = chunks[0]
    if (
        top_chunk.get("semantic_rank") is not None
        and isinstance(top_chunk.get("similarity_score"), (int, float))
        and not isinstance(top_chunk.get("similarity_score"), bool)
    ):
        return float(top_chunk["similarity_score"])
    return 0.0


def _is_relevant_document(
    document_score,
    passage_score,
    header_score,
    best_sem_sim,
    best_chunk_sem_sim=None,
):
    """Apply empirically validated multi-signal relevance criteria."""
    if document_score is None:
        return False

    if best_chunk_sem_sim is None:
        best_chunk_sem_sim = best_sem_sim

    hdr = (
        float(header_score)
        if isinstance(header_score, (int, float))
        and not isinstance(header_score, bool)
        else float("-inf")
    )
    psg = (
        float(passage_score)
        if isinstance(passage_score, (int, float))
        and not isinstance(passage_score, bool)
        else float("-inf")
    )

    # 1. Strong direct cross-encoder evidence on passages or title/abstract.
    # When title+abstract strongly disagrees (hdr < -9.5), require the
    # highest-scoring passage itself to have semantic corroboration (>= 0.62)
    # so lexical-only body matches cannot piggyback on another chunk's vector.
    strong_cross_encoder = (
        (psg >= -5.8 and (hdr >= -9.5 or best_chunk_sem_sim >= 0.62 or psg >= 0.0))
        or (hdr >= -5.5 and (best_sem_sim >= 0.55 or psg >= -6.0))
    )
    # 2. Moderate title/abstract alignment corroborated by semantic similarity.
    corroborated_header = hdr >= -8.0 and best_sem_sim >= 0.62 and psg >= -8.8
    # 3. High semantic conceptual alignment (handles synonym/paraphrase queries).
    strong_semantic = best_sem_sim >= 0.72 and max(psg, hdr) >= -11.0

    return strong_cross_encoder or corroborated_header or strong_semantic


def _is_relevant_table(table, qualified_doc_ids):
    """Return True if a table is relevant and tied to a qualified paper."""
    doc_id = str(table.get("document_id"))
    if doc_id not in qualified_doc_ids:
        return False

    reranker_score = table.get("table_reranker_score")
    if not isinstance(reranker_score, (int, float)) or isinstance(reranker_score, bool):
        return False

    sim = (
        float(table["similarity_score"])
        if isinstance(table.get("similarity_score"), (int, float))
        and not isinstance(table.get("similarity_score"), bool)
        else 0.0
    )
    has_lexical = table.get("lexical_rank") is not None

    if reranker_score >= -5.5 and (sim >= 0.55 or has_lexical):
        return True
    if sim >= 0.64 and reranker_score >= -9.0:
        return True
    return False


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


def _is_substantive_passage_fragment(text):
    """Return True if a sliced PDF passage fragment contains usable prose."""
    if not isinstance(text, str):
        return False
    stripped = text.strip()
    if not stripped:
        return False
    non_ws = re.sub(r"\s+", "", stripped)
    if len(non_ws) < 35:
        return False
    alpha_words = re.findall(r"[A-Za-z]{2,}", stripped)
    return len(alpha_words) >= 5


def _passage_overlap_ratio(first, second):
    """Compute overlap fraction relative to the shorter passage on the same page."""
    if (
        first.get("page_number") != second.get("page_number")
        or not _valid_offset(first.get("source_start"))
        or not _valid_offset(first.get("source_end"))
        or not _valid_offset(second.get("source_start"))
        or not _valid_offset(second.get("source_end"))
    ):
        return 0.0

    overlap = max(
        0,
        min(first["source_end"], second["source_end"])
        - max(first["source_start"], second["source_start"]),
    )
    if overlap <= 0:
        return 0.0

    shorter_len = min(
        first["source_end"] - first["source_start"],
        second["source_end"] - second["source_start"],
    )
    return overlap / shorter_len if shorter_len > 0 else 0.0


def get_original_passages(chunks, original_pages, document_tables=None):
    """Return original PDF passages while excluding separately displayed tables.

    Semantic chunks determine relevance only. Displayed text is always sliced
    from DocumentPage.original_text using source offsets.

    For pages with source-aware line coordinates, lines inside a returned
    table's PDF bounding box (and its immediately preceding table caption)
    are excluded from passage display. The canonical original page text is
    never modified.

    Each chunk emits at most one primary substantive passage, tiny leftover
    fragments are excluded, and overlapping passages from adjacent chunks on
    the same page are deduplicated in rank order.

    Legacy chunks without source spans retain the page-level fallback and are
    explicitly marked as imprecise.
    """

    passages_by_source = {}
    table_regions = _table_regions_by_page(document_tables or [])

    for chunk in chunks:
        document_id = chunk["document_id"]
        source_spans = chunk.get("source_spans") or []
        merged_ranges = _merge_page_ranges(source_spans)
        chunk_candidates = []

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
                    if not page_content.strip():
                        continue

                    chunk_candidates.append({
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
                        "_document_id": document_id,
                    })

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

                if not _is_substantive_passage_fragment(passage_content):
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

                chunk_candidates.append({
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
                    "_document_id": document_id,
                })

        if not chunk_candidates:
            continue

        # Keep the single longest substantive fragment for this chunk so one
        # multi-page or table-split chunk cannot consume multiple passage slots.
        best_for_chunk = max(
            chunk_candidates,
            key=lambda item: (
                len(item["content"].strip()),
                -item["page_number"],
                -item["source_start"],
            ),
        )
        source_key = (
            best_for_chunk["_document_id"],
            best_for_chunk["page_number"],
            best_for_chunk["source_start"],
            best_for_chunk["source_end"],
        )
        existing = passages_by_source.get(source_key)
        if existing is None or _chunk_rank_score(chunk) > _chunk_rank_score(existing):
            passages_by_source[source_key] = best_for_chunk

    ranked_passages = sorted(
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

    deduplicated = []
    for passage in ranked_passages:
        doc_id = passage.pop("_document_id", None)
        is_duplicate = any(
            kept_doc == doc_id and _passage_overlap_ratio(passage, kept) >= 0.45
            for kept_doc, kept in deduplicated
        )
        if not is_duplicate:
            deduplicated.append((doc_id, passage))

    return [passage for _, passage in deduplicated]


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

    # Evaluate title + abstract (or opening/abstract chunk fallback) against
    # the query so isolated body-chunk matches cannot mask off-topic papers.
    missing_abstract_doc_ids = [
        doc_id
        for doc_id, doc_chunks in grouped_documents.items()
        if not (doc_chunks[0].get("abstract") or "").strip()
    ]
    summary_fallbacks = (
        get_document_summary_fallbacks(missing_abstract_doc_ids)
        if missing_abstract_doc_ids
        else {}
    )
    document_header_candidates = []
    for doc_id, doc_chunks in grouped_documents.items():
        first_chunk = doc_chunks[0]
        abstract_text = (first_chunk.get("abstract") or "").strip()
        fallback_text = summary_fallbacks.get(doc_id)
        if not abstract_text and not fallback_text:
            abstract_text = first_chunk.get("content") or ""
        document_header_candidates.append({
            "document_id": doc_id,
            "title": get_fallback_title(first_chunk),
            "abstract": abstract_text,
            "summary_fallback": fallback_text,
        })

    reranked_headers = rerank_documents(
        query=query.strip(),
        candidates=document_header_candidates,
        top_k=max(len(document_header_candidates), 1),
    ) if document_header_candidates else []
    header_scores_by_doc = {
        item["document_id"]: item.get("document_header_reranker_score")
        for item in reranked_headers
    }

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

        passage_only_score = _document_reranker_score(chunks)
        header_reranker_score = header_scores_by_doc.get(document_id)
        best_sem_sim = _best_semantic_similarity(chunks)
        best_chunk_sem_sim = _best_chunk_semantic_similarity(chunks)
        document_relevance_score = _document_reranker_score(
            chunks,
            header_score=header_reranker_score,
            best_semantic_similarity=best_sem_sim,
        )

        if not _is_relevant_document(
            document_score=document_relevance_score,
            passage_score=passage_only_score,
            header_score=header_reranker_score,
            best_sem_sim=best_sem_sim,
            best_chunk_sem_sim=best_chunk_sem_sim,
        ):
            continue

        document_result = {
            "document_id": str(document_id),
            # Combined multi-passage, header, and semantic ranking score.
            "document_relevance_score": document_relevance_score,
            "document_header_reranker_score": header_reranker_score,
            "_best_semantic_similarity": best_sem_sim,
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

    # Rank documents using combined evidence across passages, title/abstract,
    # and semantic alignment.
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

    # When the top result is a strong direct match, prune weak tangential
    # candidates lacking strong semantic alignment.
    if document_results:
        top_score = document_results[0].get("document_relevance_score")
        if isinstance(top_score, (int, float)) and top_score >= 6.0:
            document_results = [
                doc
                for doc in document_results
                if (
                    (doc.get("document_relevance_score") or 0.0) >= 0.0
                    or (doc.get("_best_semantic_similarity") or 0.0) >= 0.66
                )
            ]

    final_documents = document_results[:limit]
    for doc in final_documents:
        doc.pop("_best_semantic_similarity", None)

    qualified_doc_ids = {doc["document_id"] for doc in final_documents}

    # Keep only relevant tables belonging to the returned qualified papers,
    # ordered by table cross-encoder score and capped at tables_per_document.
    sorted_tables = sorted(
        table_results,
        key=lambda table: table.get("table_reranker_score", float("-inf")),
        reverse=True,
    )
    relevant_tables = []
    per_doc_table_counts = defaultdict(int)
    for table in sorted_tables:
        if not _is_relevant_table(table, qualified_doc_ids):
            continue
        doc_id = str(table["document_id"])
        if per_doc_table_counts[doc_id] >= tables_per_document:
            continue
        per_doc_table_counts[doc_id] += 1
        relevant_tables.append(table)

    # Keep each document's nested relevant_tables consistent with filtered tables.
    filtered_tables_by_doc = defaultdict(list)
    for table in relevant_tables:
        filtered_tables_by_doc[str(table["document_id"])].append(table)
    for doc in final_documents:
        doc["relevant_tables"] = filtered_tables_by_doc.get(doc["document_id"], [])

    return {
        "results": final_documents,
        "relevant_tables": relevant_tables,
    }
