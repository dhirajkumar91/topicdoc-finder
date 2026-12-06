import pytest

from evaluation.run_eval import (
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    ndcg_at_k,
    precision_among_returned,
)


def test_precision_at_k_uses_k_as_denominator():
    retrieved = ["a", "b", "c", "d"]
    relevant = {"a", "b", "c", "d"}

    assert precision_at_k(retrieved, relevant, 5) == 0.8
    assert precision_at_k(retrieved, relevant, 10) == 0.4


def test_precision_at_k_returns_zero_for_no_hits():
    assert precision_at_k(["a", "b"], {"c"}, 5) == 0.0


def test_precision_at_k_returns_zero_for_empty_results():
    assert precision_at_k([], {"a"}, 5) == 0.0


def test_precision_at_k_rejects_invalid_k():
    with pytest.raises(ValueError):
        precision_at_k(["a"], {"a"}, 0)


def test_recall_at_k():
    assert recall_at_k(["a", "b"], {"a", "c"}, 2) == 0.5


def test_reciprocal_rank():
    assert reciprocal_rank(["x", "b", "a"], {"a", "b"}) == 0.5


def test_ndcg_at_k_penalizes_lower_relevant_ranks():
    score = ndcg_at_k(["a", "x", "b"], {"a", "b"}, 3)

    assert 0.0 < score < 1.0


def test_precision_among_returned():
    retrieved = ["a", "b", "c", "d"]
    relevant = {"a", "b", "c"}

    assert precision_among_returned(retrieved, relevant) == 0.75


def test_precision_among_returned_with_all_relevant():
    retrieved = ["a", "b"]
    relevant = {"a", "b", "c"}

    assert precision_among_returned(retrieved, relevant) == 1.0


def test_precision_among_returned_with_empty_results():
    assert precision_among_returned([], {"a"}) is None