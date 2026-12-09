"""Local CPU cross-encoder reranking for TopicDoc Finder candidates.

The model is loaded lazily once per process. Passage and table candidates are
copied before ranking so the original retrieval results are not mutated.
"""

from threading import Lock
from typing import Any


MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L6-v2"
MODEL_DEVICE = "cpu"
MODEL_MAX_LENGTH = 512
PREDICTION_BATCH_SIZE = 8
DEFAULT_RERANK_CANDIDATES = 50

_model = None
_model_lock = Lock()


def _get_model():
    """Load the cross-encoder once, only when the first search needs it."""
    global _model

    if _model is not None:
        return _model

    with _model_lock:
        if _model is not None:
            return _model

        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise RuntimeError(
                "Cross-encoder reranking requires sentence-transformers. "
                "Install it with: pip install sentence-transformers"
            ) from exc

        try:
            _model = CrossEncoder(
                MODEL_NAME,
                device=MODEL_DEVICE,
                max_length=MODEL_MAX_LENGTH,
            )
        except Exception as exc:
            raise RuntimeError(
                f"Could not load reranker '{MODEL_NAME}' on CPU. "
                "Check the Hugging Face model download/network access and "
                "available memory, then retry."
            ) from exc

    return _model


def _clean_text(value: Any) -> str:
    """Return a stripped string, or an empty string for other values."""
    return value.strip() if isinstance(value, str) else ""


def _build_passage_text(candidate: dict[str, Any]) -> str:
    """Build a compact context string for a passage candidate."""
    content = _clean_text(candidate.get("content"))
    title = _clean_text(candidate.get("title"))
    section = _clean_text(candidate.get("section_title"))
    parent_section = _clean_text(candidate.get("parent_section_title"))

    context_parts = []
    if title:
        context_parts.append(f"Paper title: {title}")
    if parent_section:
        context_parts.append(f"Parent section: {parent_section}")
    if section:
        context_parts.append(f"Section: {section}")
    if content:
        context_parts.append(f"Passage: {content}")

    return "\n".join(context_parts)


def _build_table_text(candidate: dict[str, Any]) -> str:
    """Build a table-aware context string for cross-encoder evaluation."""
    title = _clean_text(candidate.get("title"))
    table_title = _clean_text(candidate.get("table_title"))
    section = _clean_text(candidate.get("section_title"))
    parent_section = _clean_text(candidate.get("parent_section_title"))
    table_text = _clean_text(candidate.get("table_text"))
    footnotes = _clean_text(candidate.get("footnotes"))

    # table_text is the canonical searchable representation assembled during
    # PDF extraction. Use structured fields as context, not as replacements.
    context_parts = []
    if title:
        context_parts.append(f"Paper title: {title}")
    if parent_section:
        context_parts.append(f"Parent section: {parent_section}")
    if section:
        context_parts.append(f"Section: {section}")
    if table_title:
        context_parts.append(f"Table title: {table_title}")
    if table_text:
        context_parts.append(f"Table contents: {table_text}")
    if footnotes:
        context_parts.append(f"Table footnotes: {footnotes}")

    return "\n".join(context_parts)


def _score_candidates(
    query: str,
    candidates: list[dict[str, Any]],
    top_k: int,
    text_builder,
    score_field: str,
    rank_field: str,
    ranking_stage: str,
) -> list[dict[str, Any]]:
    """Score the first top_k usable candidates and return them by score."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Reranking query cannot be empty.")
    if top_k <= 0:
        raise ValueError("Reranking candidate limit must be greater than 0.")
    if not candidates:
        return []

    usable_candidates = []
    pairs = []

    for candidate in candidates[:top_k]:
        if not isinstance(candidate, dict):
            continue
        candidate_text = text_builder(candidate)
        if not candidate_text:
            continue
        usable_candidates.append(dict(candidate))
        pairs.append((query.strip(), candidate_text))

    if not pairs:
        return []

    model = _get_model()
    try:
        scores = model.predict(
            pairs,
            batch_size=PREDICTION_BATCH_SIZE,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
    except Exception as exc:
        raise RuntimeError(
            f"Cross-encoder {ranking_stage} scoring failed."
        ) from exc

    ranked = []
    for candidate, score in zip(usable_candidates, scores):
        candidate[score_field] = float(score)
        ranked.append(candidate)

    ranked.sort(key=lambda item: item[score_field], reverse=True)

    for rank, candidate in enumerate(ranked, start=1):
        candidate[rank_field] = rank
        candidate["ranking_stage"] = ranking_stage

    return ranked


def rerank_chunks(
    query: str,
    candidates: list[dict[str, Any]],
    top_k: int = DEFAULT_RERANK_CANDIDATES,
) -> list[dict[str, Any]]:
    """Rerank passage candidates with the local CPU cross-encoder.

    Original chunk fields, including source_spans and retrieval ranks, are
    retained. The cross-encoder score is a ranking signal, not a probability.
    """
    return _score_candidates(
        query=query,
        candidates=candidates,
        top_k=top_k,
        text_builder=_build_passage_text,
        score_field="reranker_score",
        rank_field="reranker_rank",
        ranking_stage="cross_encoder",
    )


def rerank_tables(
    query: str,
    candidates: list[dict[str, Any]],
    top_k: int = DEFAULT_RERANK_CANDIDATES,
) -> list[dict[str, Any]]:
    """Rerank structured table candidates using title, section and table text.

    Original table fields (including table_data, page_fragments and
    coordinates) are retained. The score is a ranking signal, not a
    calibrated relevance probability.
    """
    return _score_candidates(
        query=query,
        candidates=candidates,
        top_k=top_k,
        text_builder=_build_table_text,
        score_field="table_reranker_score",
        rank_field="table_reranker_rank",
        ranking_stage="table_cross_encoder",
    )
