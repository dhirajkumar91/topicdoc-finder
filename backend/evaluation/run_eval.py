"""Repeatable search relevance evaluation and diagnostic runner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

DATASET_PATH = Path(__file__).resolve().parent / "eval_dataset.json"


def precision_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float:
    """Compute Precision@K over the returned top-K list."""
    if k <= 0:
        raise ValueError("k must be positive.")
    top_k = retrieved_ids[:k]
    if not top_k:
        return 1.0 if not relevant_ids else 0.0
    hits = sum(1 for item_id in top_k if item_id in relevant_ids)
    return hits / len(top_k)


def recall_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int) -> float | None:
    """Compute Recall@K when at least one relevant item exists."""
    if not relevant_ids:
        return None
    top_k = retrieved_ids[:k]
    hits = sum(1 for item_id in top_k if item_id in relevant_ids)
    return hits / len(relevant_ids)


def reciprocal_rank(retrieved_ids: list[str], relevant_ids: set[str]) -> float | None:
    """Compute Reciprocal Rank for queries with >= 1 relevant document."""
    if not relevant_ids:
        return None
    for rank, item_id in enumerate(retrieved_ids, start=1):
        if item_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_ids: list[str], relevant_ids: set[str], k: int = 10) -> float | None:
    """Compute binary nDCG@K for queries with >= 1 relevant document."""
    if not relevant_ids:
        return None
    top_k = retrieved_ids[:k]
    dcg = 0.0
    for rank, item_id in enumerate(top_k, start=1):
        if item_id in relevant_ids:
            dcg += 1.0 / math.log2(rank + 1)

    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def evaluate_query_result(
    case: dict[str, Any],
    search_output: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate a single query response against ground truth labels."""
    relevant_doc_ids = set(case.get("relevant_doc_ids") or [])
    relevant_table_ids = set(case.get("relevant_table_ids") or [])
    strict_exclude_ids = set(case.get("strict_exclude_doc_ids") or [])

    docs = search_output.get("results") or []
    tables = search_output.get("relevant_tables") or []

    retrieved_doc_ids = [str(doc.get("document_id")) for doc in docs]
    retrieved_table_ids = [str(table.get("table_id")) for table in tables]

    strict_false_positives = [
        doc_id for doc_id in retrieved_doc_ids if doc_id in strict_exclude_ids
    ]

    if relevant_table_ids:
        table_hits = sum(
            1 for tid in retrieved_table_ids if tid in relevant_table_ids
        )
        table_precision: float | None = (
            table_hits / len(retrieved_table_ids) if retrieved_table_ids else 0.0
        )
    elif not relevant_doc_ids:
        # For negative queries, returning 0 tables is perfect (1.0), >0 is 0.0.
        table_precision = 1.0 if not retrieved_table_ids else 0.0
    else:
        table_hits = sum(
            1
            for table in tables
            if str(table.get("document_id")) in relevant_doc_ids
        )
        table_precision = (
            table_hits / len(tables) if tables else None
        )

    doc_summaries = []
    for rank, doc in enumerate(docs[:10], start=1):
        passages = doc.get("relevant_passages") or []
        doc_summaries.append({
            "rank": rank,
            "document_id": str(doc.get("document_id")),
            "title": doc.get("title"),
            "is_relevant": str(doc.get("document_id")) in relevant_doc_ids,
            "document_relevance_score": doc.get("document_relevance_score"),
            "document_header_reranker_score": doc.get("document_header_reranker_score"),
            "reranker_score": doc.get("reranker_score"),
            "similarity_score": doc.get("similarity_score"),
            "hybrid_score": doc.get("hybrid_score"),
            "semantic_rank": doc.get("semantic_rank"),
            "lexical_rank": doc.get("lexical_rank"),
            "retrieved_chunk_count": doc.get("retrieved_chunk_count"),
            "passage_count": len(passages),
            "top_passage_preview": (
                (passages[0].get("content") or "")[:160]
                if passages
                else ""
            ),
        })

    table_summaries = [
        {
            "rank": rank,
            "table_id": str(table.get("table_id")),
            "document_id": str(table.get("document_id")),
            "paper_title": table.get("title"),
            "table_title": table.get("table_title"),
            "is_relevant": (
                str(table.get("table_id")) in relevant_table_ids
                if relevant_table_ids
                else str(table.get("document_id")) in relevant_doc_ids
            ),
            "similarity_score": table.get("similarity_score"),
            "table_reranker_score": table.get("table_reranker_score"),
        }
        for rank, table in enumerate(tables[:10], start=1)
    ]

    return {
        "id": case["id"],
        "category": case["category"],
        "query": case["query"],
        "returned_doc_count": len(retrieved_doc_ids),
        "returned_table_count": len(retrieved_table_ids),
        "precision_at_5": precision_at_k(retrieved_doc_ids, relevant_doc_ids, 5),
        "precision_at_10": precision_at_k(retrieved_doc_ids, relevant_doc_ids, 10),
        "recall_at_10": recall_at_k(retrieved_doc_ids, relevant_doc_ids, 10),
        "mrr": reciprocal_rank(retrieved_doc_ids, relevant_doc_ids),
        "ndcg_at_10": ndcg_at_k(retrieved_doc_ids, relevant_doc_ids, 10),
        "table_precision": table_precision,
        "false_positives_on_negative": (
            len(retrieved_doc_ids) if not relevant_doc_ids else 0
        ),
        "strict_exclude_hits": len(strict_false_positives),
        "docs": doc_summaries,
        "tables": table_summaries,
    }


def summarize_evaluation(case_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate metrics across all evaluation queries."""
    positive_cases = [
        item for item in case_results if item["mrr"] is not None
    ]
    negative_cases = [
        item for item in case_results if item["mrr"] is None
    ]
    table_cases = [
        item for item in case_results if item["table_precision"] is not None
    ]

    def mean(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    return {
        "total_queries": len(case_results),
        "positive_queries": len(positive_cases),
        "negative_queries": len(negative_cases),
        "mean_precision_at_5_positive": mean([c["precision_at_5"] for c in positive_cases]),
        "mean_precision_at_10_positive": mean([c["precision_at_10"] for c in positive_cases]),
        "mean_recall_at_10_positive": mean([
            c["recall_at_10"] for c in positive_cases if c["recall_at_10"] is not None
        ]),
        "mean_mrr_positive": mean([c["mrr"] for c in positive_cases]),
        "mean_ndcg_at_10_positive": mean([c["ndcg_at_10"] for c in positive_cases]),
        "mean_table_precision": mean([c["table_precision"] for c in table_cases]),
        "total_negative_false_positives": sum(
            c["false_positives_on_negative"] for c in negative_cases
        ),
        "total_negative_table_false_positives": sum(
            c["returned_table_count"] for c in negative_cases
        ),
        "total_strict_exclude_hits": sum(
            c["strict_exclude_hits"] for c in case_results
        ),
    }


def load_dataset(path: Path = DATASET_PATH) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def run_live_evaluation(
    dataset_path: Path = DATASET_PATH,
    limit: int = 10,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Run live end-to-end search evaluation against PostgreSQL."""
    from search.document_search_service import search_research_papers

    dataset = load_dataset(dataset_path)
    case_results = []

    for case in dataset["queries"]:
        response = search_research_papers(
            query=case["query"],
            limit=limit,
            chunk_pool_size=max(limit * 5, 50),
            passages_per_document=2,
            table_pool_size=max(limit * 2, 10),
            tables_per_document=2,
        )
        case_results.append(evaluate_query_result(case, response))

    report = {
        "summary": summarize_evaluation(case_results),
        "cases": case_results,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)

    return report


def print_report(report: dict[str, Any]) -> None:
    summary = report["summary"]
    print("\n" + "=" * 90)
    print("SEARCH EVALUATION SUMMARY")
    print("=" * 90)
    for key, value in summary.items():
        if isinstance(value, float):
            print(f"{key}: {value:.4f}")
        else:
            print(f"{key}: {value}")

    for case in report["cases"]:
        print("\n" + "-" * 90)
        print(f"[{case['id']}] ({case['category']}) Query: {case['query']!r}")
        print(
            f"Docs={case['returned_doc_count']} | Tables={case['returned_table_count']} | "
            f"P@5={case['precision_at_5']:.3f} | P@10={case['precision_at_10']:.3f} | "
            f"MRR={case['mrr'] if case['mrr'] is None else round(case['mrr'], 3)} | "
            f"nDCG@10={case['ndcg_at_10'] if case['ndcg_at_10'] is None else round(case['ndcg_at_10'], 3)} | "
            f"TableP={case['table_precision'] if case['table_precision'] is None else round(case['table_precision'], 3)} | "
            f"StrictExclHits={case['strict_exclude_hits']}"
        )
        for doc in case["docs"][:5]:
            rel_flag = "REL" if doc["is_relevant"] else "IRR"
            doc_score = doc["document_relevance_score"]
            sim_score = doc["similarity_score"]
            print(
                f"  #{doc['rank']} [{rel_flag}] doc_rel={doc_score if doc_score is None else round(doc_score, 3)} "
                f"sim={sim_score if sim_score is None else round(sim_score, 3)} "
                f"sem={doc['semantic_rank']} lex={doc['lexical_rank']} "
                f"chunks={doc['retrieved_chunk_count']} | {doc['title']}"
            )
        if case["tables"]:
            print("  Top tables:")
            for tbl in case["tables"][:5]:
                rel_flag = "REL" if tbl["is_relevant"] else "IRR"
                t_score = tbl["table_reranker_score"]
                print(
                    f"    T#{tbl['rank']} [{rel_flag}] rerank={t_score if t_score is None else round(t_score, 3)} "
                    f"sim={round(tbl['similarity_score'], 3) if tbl['similarity_score'] is not None else None} | "
                    f"{tbl['paper_title']} :: {tbl['table_title']}"
                )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TopicDoc Finder search evaluation.")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output path.")
    parser.add_argument("--limit", type=int, default=10, help="Document limit per query.")
    args = parser.parse_args()

    report = run_live_evaluation(limit=args.limit, output_path=args.output)
    print_report(report)


if __name__ == "__main__":
    main()
