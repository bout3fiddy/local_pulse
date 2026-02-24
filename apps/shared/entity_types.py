"""
Standardized Entity Types - SINGLE SOURCE OF TRUTH.

This module defines the canonical entity type taxonomy used throughout
the Local Pulse system. ALL entity type logic MUST reference this enum.

Critical Components:
    - EntityType: Enum defining all valid entity types
    - normalize(): Maps any variation to standard type
    - Properties: is_venue, is_musical, is_performer for routing logic

Used By:
    - Stage 2 (Vision): apps/vision_worker/vision_processor.py
    - Stage 3 (Enrichment): apps/enrichment_worker/main.py
    - Stage 3 (Orchestrator): apps/de_onderbuik/enrichment/orchestrator.py
    - Frontend: apps/frontend/database.py

Design Decisions:
    - Inherits from str for JSON/database compatibility
    - normalize() handles 76+ legacy variations from old data
    - Properties enable clean routing logic (e.g., if entity.is_musical)
    - No magic strings anywhere else in codebase

Navigation Guide:
    1. EntityType enum defines all valid types
    2. normalize() classmethod maps variations to standard types
    3. Properties provide semantic checks for routing logic

@summary: Canonical entity type definitions for entire pipeline
"""

import logging
from dataclasses import dataclass
from enum import Enum
from threading import Lock

logger = logging.getLogger(__name__)

UNKNOWN_ENTITY_TYPE_EMPTY_LABEL = "<empty>"
UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL = "<overflow>"
UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS = 256
_UNKNOWN_ENTITY_TYPE_COUNTS: dict[str, int] = {}
_UNKNOWN_ENTITY_TYPE_COUNTS_LOCK = Lock()


class UnknownEntityTypeError(ValueError):
    """Raised when strict normalization rejects an unknown entity type."""


@dataclass(frozen=True)
class EntityNormalizationResult:
    """Normalization outcome with explicit unknown-type signaling metadata."""

    raw_type: str
    normalized_type: "EntityType"
    is_unknown: bool


class EntityType(str, Enum):
    """
    Standardized entity types for event data.

    Inherits from str to maintain JSON/database compatibility while
    providing enum safety and validation.

    @type VENUE: str
    @ivar VENUE: Venues and locations where events occur

    @type MUSICAL_PERFORMER: str
    @ivar MUSICAL_PERFORMER: Anyone performing music (bands, DJs, solo musicians)

    @type VISUAL_ARTIST: str
    @ivar VISUAL_ARTIST: Non-musical performers and visual artists

    @type ORGANIZATION: str
    @ivar ORGANIZATION: Organizations, collectives, NGOs, sponsors

    @type EVENT: str
    @ivar EVENT: Festivals and promoter brands

    @type UNKNOWN: str
    @ivar UNKNOWN: Fallback for unrecognized types
    """

    # Venues and locations
    VENUE = "venue"

    # Musical performers (consolidates band, dj, musician)
    MUSICAL_PERFORMER = "musical_performer"

    # Non-musical performers and artists (consolidates performer, artist, illustrator)
    VISUAL_ARTIST = "visual_artist"

    # Organizations (consolidates organization, collective, sponsor)
    ORGANIZATION = "organization"

    # Events and brands
    EVENT = "event"

    # Fallback
    UNKNOWN = "unknown"

    @classmethod
    def normalize(
        cls,
        raw_type: str | None,
        *,
        strict: bool = False,
    ) -> "EntityType":
        """
        Normalize freeform entity type string to standard enum.

        Handles all 76+ variations currently in the database from legacy
        LLM outputs that didn't have constrained entity types.

        Uses TYPE_KEYWORD_MAPPINGS for extensibility - new types can be added
        by updating the mapping without modifying this method (OCP compliant).

        Examples:
            >>> EntityType.normalize("Venue")
            <EntityType.VENUE: 'venue'>
            >>> EntityType.normalize("musician/band")
            <EntityType.MUSICAL_PERFORMER: 'musical_performer'>
            >>> EntityType.normalize("DJ/Performer")
            <EntityType.MUSICAL_PERFORMER: 'musical_performer'>

        @type raw_type: str
        @param raw_type: Raw entity type string from vision/enrichment

        @rtype: EntityType
        @return: Normalized EntityType enum value
        """
        result = normalize_entity_type(raw_type, strict=strict)
        return result.normalized_type

    @property
    def is_venue(self) -> bool:
        """
        Check if entity is a venue/location.

        Used for routing to Google Places enrichment and frontend display.

        @rtype: bool
        @return: True if entity is a venue
        """
        return self == EntityType.VENUE

    @property
    def is_musical(self) -> bool:
        """
        Check if entity is a musical performer.

        Used for routing to Spotify enrichment (musicians need Spotify data).

        @rtype: bool
        @return: True if entity is a musical performer
        """
        return self == EntityType.MUSICAL_PERFORMER

    @property
    def is_performer(self) -> bool:
        """
        Check if entity is any kind of performer (musical or visual).

        Used for filtering performers vs venues in frontend display.

        @rtype: bool
        @return: True if entity is a performer or artist
        """
        return self in (EntityType.MUSICAL_PERFORMER, EntityType.VISUAL_ARTIST)


TYPE_KEYWORD_MAPPINGS: dict[EntityType, tuple[str, ...]] = {
    EntityType.VENUE: (
        "venue",
        "location",
        "club",
        "bar",
        "museum",
        "gallery",
        "theater",
        "theatre",
        "brewpub",
        "pub",
        "cafe",
    ),
    EntityType.MUSICAL_PERFORMER: (
        "band",
        "dj",
        "musician",
        "musical",
        "ensemble",
        "rapper",
        "singer",
        "vocalist",
        "mc",
    ),
    EntityType.VISUAL_ARTIST: (
        "performer",
        "artist",
        "illustrator",
        "designer",
        "photographer",
        "visual",
        "creator",
        "act",
    ),
    EntityType.ORGANIZATION: (
        "organization",
        "collective",
        "company",
        "group",
        "agency",
        "foundation",
        "studio",
        "body",
        "sponsor",
        "funder",
        "funding",
        "ngo",
    ),
    EntityType.EVENT: (
        "event",
        "festival",
        "series",
        "program",
        "promoter",
        "brand",
        "presenter",
        "organizer",
    ),
}


def _track_unknown_entity_type(raw_type: str) -> None:
    normalized_raw = raw_type.strip().lower() or UNKNOWN_ENTITY_TYPE_EMPTY_LABEL
    with _UNKNOWN_ENTITY_TYPE_COUNTS_LOCK:
        if normalized_raw in _UNKNOWN_ENTITY_TYPE_COUNTS:
            _UNKNOWN_ENTITY_TYPE_COUNTS[normalized_raw] += 1
            return

        distinct_label_limit = UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS - 1
        if len(_UNKNOWN_ENTITY_TYPE_COUNTS) < distinct_label_limit:
            _UNKNOWN_ENTITY_TYPE_COUNTS[normalized_raw] = 1
            return

        _UNKNOWN_ENTITY_TYPE_COUNTS[UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL] = (
            _UNKNOWN_ENTITY_TYPE_COUNTS.get(UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL, 0) + 1
        )


def normalize_entity_type(
    raw_type: str | None,
    *,
    strict: bool = False,
) -> EntityNormalizationResult:
    """Normalize an entity type and return explicit unknown-state metadata."""
    normalized_raw = raw_type or ""
    if not normalized_raw.strip():
        _track_unknown_entity_type(normalized_raw)
        if strict:
            raise UnknownEntityTypeError("Entity type is required in strict mode")
        return EntityNormalizationResult(
            raw_type=normalized_raw,
            normalized_type=EntityType.UNKNOWN,
            is_unknown=True,
        )

    candidate = normalized_raw.lower().strip()
    for entity_type, keywords in TYPE_KEYWORD_MAPPINGS.items():
        if any(keyword in candidate for keyword in keywords):
            return EntityNormalizationResult(
                raw_type=normalized_raw,
                normalized_type=entity_type,
                is_unknown=False,
            )

    _track_unknown_entity_type(normalized_raw)
    logger.warning("Unknown entity type encountered: '%s' - defaulting to UNKNOWN", normalized_raw)
    if strict:
        raise UnknownEntityTypeError(f"Unknown entity type: {normalized_raw}")

    return EntityNormalizationResult(
        raw_type=normalized_raw,
        normalized_type=EntityType.UNKNOWN,
        is_unknown=True,
    )


def get_unknown_entity_type_counts(*, limit: int = 10) -> list[tuple[str, int]]:
    """Return top unknown entity type labels for taxonomy drift monitoring."""
    sorted_counts = sorted(
        _UNKNOWN_ENTITY_TYPE_COUNTS.items(),
        key=lambda item: item[1],
        reverse=True,
    )
    return sorted_counts[:limit]


@dataclass
class PosterResultBase:
    success: bool
    poster_id: str
    processing_time: float = 0.0
    error: str | None = None


__all__ = [
    "EntityType",
    "TYPE_KEYWORD_MAPPINGS",
    "PosterResultBase",
    "EntityNormalizationResult",
    "UnknownEntityTypeError",
    "normalize_entity_type",
    "get_unknown_entity_type_counts",
]
