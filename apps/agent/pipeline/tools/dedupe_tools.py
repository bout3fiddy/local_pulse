from __future__ import annotations

from typing import Any

from apps.ingestion.core.duplicate_checker import DuplicateChecker


def check_duplicates(
    similar_posters: list[dict[str, Any]] | None,
    *,
    min_similarity: float,
) -> dict[str, Any] | None:
    checker = DuplicateChecker()
    match = checker.find_best_match(
        similar_posters or [],
        min_similarity=min_similarity,
    )
    if not match:
        return None
    return {
        "poster_id": match.poster_id,
        "similarity": match.similarity,
    }


__all__ = ["check_duplicates"]
