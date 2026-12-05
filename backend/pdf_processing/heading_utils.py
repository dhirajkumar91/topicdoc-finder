import re


REFERENCE_SECTION_NAMES = {
    "references",
    "bibliography",
}


def normalize_section_heading(text):
    """
    Normalize a section heading for comparison without changing
    the original heading stored in the document.

    Examples:
        "7. References"       -> "references"
        "References:"        -> "references"
        "8.1 Bibliography"   -> "bibliography"
        "1. Introduction"   -> "introduction"
    """
    normalized = re.sub(r"\s+", " ", str(text or "")).strip().lower()

    # Remove a leading section number, e.g. 7., 8.1, or 2.3.1.
    normalized = re.sub(
        r"^\d+(?:\.\d+)*\.?\s+",
        "",
        normalized,
    )

    # Remove common punctuation around the heading.
    return normalized.strip(" \t\r\n:;,.")


def is_reference_heading(text):
    """Return True when text identifies a references/bibliography section."""
    return normalize_section_heading(text) in REFERENCE_SECTION_NAMES