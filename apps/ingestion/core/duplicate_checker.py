"""Duplicate detection utilities for Stage 1 ingestion."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DuplicateMatch:
    """Represents a potential duplicate match."""

    poster_id: str
    similarity: float


class DuplicateChecker:
    """Select the best duplicate match from model service results."""

    def find_best_match(
        self,
        similar_posters: Sequence[dict[str, Any]],
        *,
        min_similarity: float,
    ) -> DuplicateMatch | None:
        if not similar_posters:
            return None

        best_match = max(similar_posters, key=lambda item: float(item.get("similarity", 0.0)))
        similarity = float(best_match.get("similarity", 0.0))
        if similarity < min_similarity:
            return None

        poster_id = str(best_match.get("poster_id"))
        return DuplicateMatch(poster_id=poster_id, similarity=similarity)
