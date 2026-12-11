"""The ranking metrics of the evaluation, on hand-computed examples."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evaluation"))

from metrics import covered, precision_at, recall_at, reciprocal_rank  # noqa: E402

TRUTH = {"a", "b", "c"}
RANKED = ["x", "a", "y", "b", "z", "c"]
rel = lambda item: {item} & TRUTH  # noqa: E731


def test_precision_counts_missing_results_as_misses():
    assert precision_at(RANKED, rel, 5) == 2 / 5
    assert precision_at(["a"], rel, 5) == 1 / 5
    assert precision_at([], rel, 5) == 0.0
    assert precision_at(RANKED, rel) == 3 / 6


def test_recall_and_mrr():
    assert recall_at(RANKED, rel, TRUTH, 5) == 2 / 3
    assert recall_at(RANKED, rel, TRUTH) == 1.0
    assert reciprocal_rank(RANKED, rel) == 1 / 2
    assert reciprocal_rank(["x", "y"], rel) == 0.0


def test_one_result_can_cover_several_answers():
    whole_class = lambda item: TRUTH if item == "class" else set()  # noqa: E731
    assert covered(["class"], whole_class) == TRUTH
    assert recall_at(["class", "x"], whole_class, TRUTH, 5) == 1.0
    assert precision_at(["class", "x"], whole_class, 5) == 1 / 5
