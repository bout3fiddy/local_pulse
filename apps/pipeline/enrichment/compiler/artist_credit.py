"""Artist credit models for compiler pipeline."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ArtistCredit:
    name: str
    slug: str
    role: str | None = None
    instagram_url: str | None = None
    website_url: str | None = None


__all__ = ["ArtistCredit"]
