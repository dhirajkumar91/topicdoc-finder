from evaluation.run_eval import (
    evaluate_query_result,
    load_dataset,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    summarize_evaluation,
)


def test_eval_dataset_is_valid_and_covers_required_queries():
    dataset = load_dataset()
    queries = dataset["queries"]
    query_texts = [item["query"] for item in queries]

    assert "Factors influencing teenage exercise habits" in query_texts
    assert "Machine learning applications in healthcare" in query_texts
    assert len(queries) >= 8


def test_ranking_metrics_calculations():
    retrieved = ["d2", "d1", "d3", "d4"]
    relevant = {"d1", "d3"}

    assert precision_at_k(retrieved, relevant, 5) == 0.5
    assert recall_at_k(retrieved, relevant, 5) == 1.0
    assert reciprocal_rank(retrieved, relevant) == 0.5
    ndcg = ndcg_at_k(retrieved, relevant, 10)
    assert ndcg is not None and 0.0 < ndcg < 1.0


def test_negative_query_evaluation_flags_false_positives():
    case = {
        "id": "neg",
        "category": "negative",
        "query": "Factors influencing teenage exercise habits",
        "relevant_doc_ids": [],
        "relevant_table_ids": [],
        "strict_exclude_doc_ids": ["bad-1"],
    }
    output = {
        "results": [{"document_id": "bad-1", "title": "Eyesight"}],
        "relevant_tables": [{"table_id": "t1", "document_id": "bad-1"}],
    }
    res = evaluate_query_result(case, output)
    assert res["precision_at_10"] == 0.0
    assert res["false_positives_on_negative"] == 1
    assert res["strict_exclude_hits"] == 1
    assert res["table_precision"] == 0.0

    summary = summarize_evaluation([res])
    assert summary["total_negative_false_positives"] == 1
    assert summary["total_negative_table_false_positives"] == 1
