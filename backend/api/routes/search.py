from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException

from api.schemas.search import SearchRequest, SearchResponse
from search.document_search_service import search_research_papers
from search.search_summarizer import build_summary


router = APIRouter()


def serialize_value(value):
    """Convert UUIDs and dates into JSON-friendly values."""

    if isinstance(value, UUID):
        return str(value)

    if isinstance(value, (date, datetime)):
        return value.isoformat()

    if isinstance(value, dict):
        return {
            key: serialize_value(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [serialize_value(item) for item in value]

    return value


def serialize_passage(passage):
    """Serialize one passage without repeating text already present in blocks."""

    serialized = dict(passage)
    blocks = serialized.get("blocks")

    # Structured blocks are the canonical display representation. Preserve
    # content only for legacy passages that do not have usable blocks.
    has_structured_blocks = isinstance(blocks, list) and any(
        isinstance(block, dict)
        and isinstance(block.get("text"), str)
        and block["text"].strip()
        for block in blocks
    )

    if has_structured_blocks:
        serialized.pop("content", None)

    return serialize_value(serialized)


def serialize_paper(paper):
    """Serialize a paper without duplicating tables or exposing local paths."""

    serialized = {}

    for key, value in paper.items():
        # Tables are returned once in SearchResponse.relevant_tables.
        if key == "relevant_tables":
            serialized[key] = []
            continue

        # Never expose server-local filesystem paths through the public API.
        if key == "file_path":
            continue

        if key == "authors":
            serialized[key] = serialize_value(value or [])
        elif key == "relevant_passages":
            serialized[key] = [serialize_passage(item) for item in (value or [])]
        else:
            serialized[key] = serialize_value(value)

    return serialized


def serialize_table(table):
    """
    Serialize the lightweight table preview.

    Heavy extraction fields are fetched later from GET /api/tables/{table_id}.
    Keep normalized table_data because the current UI uses it to render the
    initial table preview.
    """

    detail_fields = {
        "raw_table_data",
        "table_text",
        "footnotes",
        "page_fragments",
        "coordinates",
    }

    # Clean table_data preview without inventing values.
    raw_rows = table.get("table_data")
    cleaned_rows = []
    if isinstance(raw_rows, (list, tuple)):
        for row in raw_rows:
            if isinstance(row, (list, tuple)):
                cleaned = []
                for cell in row:
                    if cell is None:
                        cleaned.append("")
                    elif isinstance(cell, str):
                        t = cell.strip().replace("......", "").replace("....", "").replace("..", "").strip()
                        cleaned.append(t)
                    else:
                        cleaned.append(cell)
                if all(str(c).strip() == "" or str(c).strip() in ("*", "-", "—") for c in cleaned):
                    continue
                cleaned_rows.append(cleaned)
            else:
                cleaned_rows.append(raw_rows)

    preview = {
        key: value
        for key, value in table.items()
        if key not in detail_fields and key != "file_path"
    }
    if "table_data" in preview:
        preview["table_data"] = cleaned_rows

    return serialize_value(preview)


@router.post("/", response_model=SearchResponse, response_model_exclude_none=True)
def search_endpoint(request: SearchRequest):
    try:
        search_data = search_research_papers(
            query=request.query,
            limit=request.limit,
            chunk_pool_size=max(request.limit * 5, 50),
            passages_per_document=2,
            table_pool_size=max(request.limit * 2, 10),
            tables_per_document=2,
        )

        document_results = search_data.get("results", [])
        table_results = search_data.get("relevant_tables", [])

        serialized_results = [
            serialize_paper(paper)
            for paper in document_results
        ]
        serialized_tables = [
            serialize_table(table)
            for table in table_results
        ]

        # Generate the overall summary FIRST so it gets priority access to the
        # LLM rate-limit slot before per-document calls consume retries/time.
        try:
            summary = build_summary(
                query=request.query.strip(),
                results=document_results,
                tables=table_results,
                total_results=len(serialized_results),
            )
        except Exception:
            # Summarization must never degrade search results.
            summary = {
                "status": "extractive",
                "model_used": None,
                "executive_synthesis": "Summarization fell back to extractive mode for this request due to an error.",
                "key_findings_methods_quantitative_highlights": "Not supported by the retrieved evidence.",
                "research_gaps_limitations": "Not supported by the retrieved evidence.",
                "actionable_research_directions": "Not supported by the retrieved evidence.",
                "citations": [],
            }

        # Generate a per-document summary for each matched document, grounded
        # in that document's full stored chunks and tables.
        per_document_summaries = {}
        for paper in document_results:
            doc_id = str(paper.get("document_id", ""))
            doc_tables = [
                t for t in table_results
                if str(t.get("document_id")) == doc_id
            ]
            try:
                per_document_summaries[doc_id] = build_summary(
                    query=request.query.strip(),
                    results=[paper],
                    tables=doc_tables,
                    total_results=1 if paper else 0,
                )
            except Exception:
                per_document_summaries[doc_id] = {
                    "status": "extractive",
                    "model_used": None,
                    "executive_synthesis": "Summarization fell back to extractive mode due to an error.",
                    "key_findings_methods_quantitative_highlights": "Not supported by the retrieved evidence.",
                    "research_gaps_limitations": "Not supported by the retrieved evidence.",
                    "actionable_research_directions": "Not supported by the retrieved evidence.",
                    "citations": [],
                }

        # Attach per-document summary to each serialized result.
        for serialized, paper in zip(serialized_results, document_results):
            doc_id = str(paper.get("document_id", ""))
            serialized["summary"] = per_document_summaries.get(doc_id)

        return {
            "query": request.query.strip(),
            "total_results": len(serialized_results),
            "results": serialized_results,
            "total_tables": len(serialized_tables),
            "relevant_tables": serialized_tables,
            "summary": summary,
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        # Keep internal exception details in server logs, not in the API response.
        raise HTTPException(
            status_code=500,
            detail="An error occurred while searching research papers.",
        ) from exc
