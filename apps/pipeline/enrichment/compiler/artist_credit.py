"""Artist credit models for compiler pipeline."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ArtistCredit:
    name: str
    slug: str
    role: str | None = None


__all__ = ["ArtistCredit"]
