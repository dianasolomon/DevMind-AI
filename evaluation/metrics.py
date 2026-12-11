"""
Ranking metrics used by the evaluation.

`ranked` is a list of results, best first. `relevant(item)` returns the set of
ground-truth answers that result covers (empty when it is not relevant), so one
retrieved class can cover several of its methods.
"""

from __future__ import annotations

from typing import Callable, Hashable, Iterable, Sequence, TypeVar

T = TypeVar("T")


def covered(ranked: Sequence[T], relevant: Callable[[T], Iterable[Hashable]], k: int | None = None) -> set:
    """Ground-truth answers found in the first k results (all results when k is None)."""
    found: set = set()
    for item in ranked[:k] if k is not None else ranked:
        found |= set(relevant(item))
    return found


def precision_at(ranked: Sequence[T], relevant: Callable[[T], Iterable[Hashable]], k: int | None = None) -> float:
    """Share of the first k results that are relevant. Fewer than k results count as misses."""
    window = ranked[:k] if k is not None else ranked
    denominator = k if k is not None else len(window)
    if denominator == 0:
        return 0.0
    return sum(1 for item in window if set(relevant(item))) / denominator


def recall_at(ranked: Sequence[T], relevant: Callable[[T], Iterable[Hashable]], truth: set,
              k: int | None = None) -> float:
    """Share of the ground-truth answers found in the first k results."""
    if not truth:
        return 0.0
    return len(covered(ranked, relevant, k) & truth) / len(truth)


def reciprocal_rank(ranked: Sequence[T], relevant: Callable[[T], Iterable[Hashable]]) -> float:
    """1 / rank of the first relevant result, 0 when there is none."""
    for rank, item in enumerate(ranked, 1):
        if set(relevant(item)):
            return 1.0 / rank
    return 0.0


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0
