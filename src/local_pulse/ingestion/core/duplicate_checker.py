"""Duplicate detection utilities for Stage 1 ingestion."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DuplicateMatch:
    """Represents a potential duplicate match."""

    poster_id: str
    similarity: float
