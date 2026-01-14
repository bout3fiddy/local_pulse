"""Extract artist/illustrator credits from context documents."""

from __future__ import annotations

import re
from dataclasses import dataclass

from apps.frontend.services.slug_service import create_slug


@dataclass(frozen=True)
class ArtistCredit:
    name: str
    slug: str
    role: str | None = None


CREDIT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bArtwork\s+by\s*[:\-]?\s*(.+)$", re.IGNORECASE), "Artwork"),
    (re.compile(r"\bIllustration\s*[:\-]?\s*(.+)$", re.IGNORECASE), "Illustration"),
    (re.compile(r"\bIllustrated\s+by\s*[:\-]?\s*(.+)$", re.IGNORECASE), "Illustration"),
    (re.compile(r"\bPoster\s+by\s*[:\-]?\s*(.+)$", re.IGNORECASE), "Poster"),
    (re.compile(r"\bGraphic\s+Design\s+by\s*[:\-]?\s*(.+)$", re.IGNORECASE), "Graphic Design"),
    (re.compile(r"\bDesign\s+by\s*[:\-]?\s*(.+)$", re.IGNORECASE), "Design"),
)

NAME_SPLIT_PATTERN = re.compile(r"\s*(?:,|&|\band\b|\+)\s*", re.IGNORECASE)
TRAILING_PUNCTUATION_PATTERN = re.compile(r"[\s\-–—:;,.]+$")


def extract_artist_credits(context_document: str) -> list[ArtistCredit]:
    """Extract artist credits from a context document using explicit credit phrases."""
    if not context_document:
        return []

    credits: list[ArtistCredit] = []
    seen: set[str] = set()

    for line in context_document.splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        for pattern, role in CREDIT_PATTERNS:
            match = pattern.search(candidate)
            if not match:
                continue
            names = _split_credit_names(match.group(1))
            for name in names:
                slug = create_slug(name)
                dedupe_key = slug or name.lower()
                if not dedupe_key or dedupe_key in seen:
                    continue
                credits.append(ArtistCredit(name=name, slug=slug, role=role))
                seen.add(dedupe_key)
            break

    return credits


def _split_credit_names(value: str) -> list[str]:
    cleaned = value.strip()
    cleaned = cleaned.strip("()[]{}")
    cleaned = TRAILING_PUNCTUATION_PATTERN.sub("", cleaned)
    if not cleaned:
        return []

    parts = [part.strip() for part in NAME_SPLIT_PATTERN.split(cleaned)]
    names = [part for part in parts if part]
    return names


__all__ = ["ArtistCredit", "extract_artist_credits"]
