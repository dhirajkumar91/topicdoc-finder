"""Evidence and quality filtering for retrieved passage chunks."""

from __future__ import annotations

import re
from typing import Any


# Section headings that frequently repeat query terms without providing
# substantive scientific evidence.
NON_EVIDENTIARY_SECTION_PATTERNS = (
    r"references?",
    r"bibliograph(?:y|ies)",
    r"acknowledg(?:e)?ments?",
    r"authorship\s+contributions?",
    r"credit\s+authorship\s+contribution(?:\s+statement)?",
    r"author(?:\(s\)|s)?\s+contributions?",
    r"contributors?",
    r"conflicts?\s+of\s+interest",
    r"competing\s+(?:financial\s+)?interests?",
    r"declaration(?:s)?(?:\s+of\s+(?:competing\s+)?interests?)?",
    r"funding(?:\s+(?:information|statement|sources?|acquisition))?",
    r"financial\s+support",
    r"data\s+availability(?:\s+statement)?",
    r"code\s+availability",
    r"ethic(?:s|al)\s*(?:statement|approval|committee|considerations)?",
    r"institutional\s+review\s+board",
    r"informed\s+consent",
    r"consent\s+for\s+publication",
    r"publisher(?:'|’)?s\s+note",
    r"supplementary\s+(?:material|materials|information|data)",
    r"appendi(?:x|ces)",
    r"abbreviations?",
    r"nomenclature",
    r"correspondence",
    r"corresponding\s+author",
    r"article\s+info",
    r"highlights?",
)

_CREDIT_ROLE_TERMS = (
    "conceptualization",
    "data curation",
    "formal analysis",
    "funding acquisition",
    "investigation",
    "methodology",
    "project administration",
    "resources",
    "software",
    "supervision",
    "validation",
    "visualization",
    "writing – original draft",
    "writing - original draft",
    "writing – review & editing",
    "writing - review & editing",
    "writing – review",
    "writing - review",
)

_BOILERPLATE_LINE_RE = re.compile(
    r"(?:\b(?:e-?issn|issn|doi)\s*:|https?://|www\.|\bemail\s*:|@|"
    r"©|\bcopyright\b|\ball\s+rights\s+reserved\b|^\s*pg\.?\s*\d+\b|"
    r"\bvolume\s*:\s*\d+\b|\bissue\s*:\s*\d+\b)",
    flags=re.IGNORECASE,
)

_AFFILIATION_RE = re.compile(
    r"\b(?:department\s+of|university|college\s+of|institute\s+of|"
    r"asst\.?\s*professor|assistant\s+professor|associate\s+professor|"
    r"professor|faculty\s+of|school\s+of)\b",
    flags=re.IGNORECASE,
)

_REFERENCE_LINE_RE = re.compile(
    r"^\s*(?:\[\d+\]|\d{1,3}\.\s+[A-Z][a-z]+,?\s+[A-Z])"
)


def normalize_section_label(value: Any) -> str:
    """Normalize a section heading for reliable section-type checks."""
    if not isinstance(value, str):
        return ""

    normalized = value.strip().lower()
    normalized = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s*", "", normalized)
    normalized = re.sub(r"[\s:.\-–—]+$", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def is_non_evidentiary_chunk(chunk: dict[str, Any]) -> bool:
    """Return True when a chunk belongs to references or administrative matter."""
    section_values = (
        chunk.get("section_title"),
        chunk.get("parent_section_title"),
    )

    for value in section_values:
        heading = normalize_section_label(value)
        if not heading:
            continue

        if any(
            re.match(rf"^{pattern}(?:\b|$)", heading, flags=re.IGNORECASE)
            for pattern in NON_EVIDENTIARY_SECTION_PATTERNS
        ):
            return True

    return False


def is_low_quality_chunk(chunk: dict[str, Any]) -> bool:
    """Conservatively filter unusable boilerplate, OCR noise, and metadata.

    Preserves short scientific findings (e.g. 80-150 char sentences with
    experimental results) while rejecting headers, page numbers, axis ticks,
    pure CRediT author contribution blocks, and pure reference entries.
    """
    content = chunk.get("content")
    if not isinstance(content, str):
        return True

    stripped = content.strip()
    if not stripped:
        return True

    non_ws = re.sub(r"\s+", "", stripped)
    if len(non_ws) < 25:
        return True

    alpha_words = re.findall(r"[A-Za-z]{2,}", stripped)
    if len(alpha_words) < 4:
        return True

    lines = [line.strip() for line in stripped.splitlines() if line.strip()]
    if not lines:
        return True

    # Reject chart-axis/numeric tick fragments lacking substantive prose.
    numeric_tokens = re.findall(r"[-+]?\d+(?:[.,]\d+)?%?", stripped)
    if len(alpha_words) < 6 and len(numeric_tokens) >= len(alpha_words):
        return True

    # Reject chunks dominated by journal metadata, URLs, emails, or page labels.
    boilerplate_lines = sum(
        1 for line in lines if _BOILERPLATE_LINE_RE.search(line)
    )
    if boilerplate_lines / len(lines) >= 0.6 and len(alpha_words) < 35:
        return True

    # Reject CRediT authorship contribution blocks even when misfiled under a
    # body or truncated heading.
    lowered = stripped.lower()
    credit_hits = sum(1 for term in _CREDIT_ROLE_TERMS if term in lowered)
    if credit_hits >= 3 and len(stripped) < 1200:
        return True

    # Reject short author/affiliation blocks without scientific findings.
    if len(stripped) < 240 and _AFFILIATION_RE.search(stripped):
        if "." not in stripped or len(alpha_words) < 25:
            return True

    # Reject raw bibliography/reference list chunks that slipped past sectioning.
    ref_lines = sum(1 for line in lines if _REFERENCE_LINE_RE.match(line))
    if ref_lines >= 3 and ref_lines / len(lines) >= 0.5:
        return True

    return False


def filter_evidence_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove non-evidentiary sections and low-quality chunks before ranking."""
    return [
        chunk
        for chunk in chunks
        if (
            isinstance(chunk, dict)
            and not is_non_evidentiary_chunk(chunk)
            and not is_low_quality_chunk(chunk)
        )
    ]
