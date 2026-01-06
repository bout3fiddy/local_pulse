"""Tests for DuplicateChecker selection logic."""

from __future__ import annotations

from apps.ingestion.core.duplicate_checker import DuplicateChecker


def test_find_best_match_returns_none_for_empty() -> None:
    checker = DuplicateChecker()

    assert checker.find_best_match([], min_similarity=0.9) is None


def test_find_best_match_respects_threshold() -> None:
    checker = DuplicateChecker()

    posters = [
        {"poster_id": "a", "similarity": 0.5},
        {"poster_id": "b", "similarity": 0.7},
    ]

    assert checker.find_best_match(posters, min_similarity=0.8) is None


def test_find_best_match_selects_highest_similarity() -> None:
    checker = DuplicateChecker()

    posters = [
        {"poster_id": "a", "similarity": 0.91},
        {"poster_id": "b", "similarity": 0.99},
        {"poster_id": "c", "similarity": 0.95},
    ]

    match = checker.find_best_match(posters, min_similarity=0.9)

    assert match is not None
    assert match.poster_id == "b"
    assert match.similarity == 0.99
