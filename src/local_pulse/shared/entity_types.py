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
    - Stage 3 (Enrichment): src/local_pulse/enrichment_worker/main.py
    - Stage 3 (Orchestrator): apps/de_onderbuik/enrichment/orchestrator.py
    - Frontend: src/local_pulse/public_runtime/database.py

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
KEYWORD_ABBREVIATION_MAX_LENGTH = 2


class UnknownEntityTypeTracker:
    """Thread-safe tracker for bounded unknown entity type counters."""

    def __init__(self, max_labels: int) -> None:
        self._max_labels = max_labels
        self._counts: dict[str, int] = {}
        self._lock = Lock()

    def track(self, raw_type: str) -> None:
        normalized_raw = raw_type.strip().lower() or UNKNOWN_ENTITY_TYPE_EMPTY_LABEL
        with self._lock:
            if normalized_raw in self._counts:
                self._counts[normalized_raw] += 1
                return

            distinct_label_limit = self._max_labels - 1
            if len(self._counts) < distinct_label_limit:
                self._counts[normalized_raw] = 1
                return

            self._counts[UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL] = (
                self._counts.get(UNKNOWN_ENTITY_TYPE_OVERFLOW_LABEL, 0) + 1
            )

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counts)

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()


_UNKNOWN_ENTITY_TYPE_TRACKER = UnknownEntityTypeTracker(
    max_labels=UNKNOWN_ENTITY_TYPE_TRACKING_MAX_LABELS
)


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

    @type PERFORMER: str
    @ivar PERFORMER: Non-musical performers (speakers, artists, hosts, curators)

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

    # Non-musical performers (speakers, artists, hosts, curators, instructors)
    PERFORMER = "performer"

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
        Check if entity is any kind of performer (musical or non-musical).

        Used for filtering performers vs venues in frontend display.

        @rtype: bool
        @return: True if entity is a performer or artist
        """
        return self in (EntityType.MUSICAL_PERFORMER, EntityType.PERFORMER)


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
    EntityType.PERFORMER: (
        "performer",
        "artist",
        "visual_artist",
        "illustrator",
        "designer",
        "photographer",
        "visual",
        "creator",
        "act",
        "speaker",
        "author",
        "writer",
        "host",
        "instructor",
        "teacher",
        "lecturer",
        "panelist",
        "curator",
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


def _legacy_keyword_label(keyword: str) -> str:
    return keyword.upper() if len(keyword) <= KEYWORD_ABBREVIATION_MAX_LENGTH else keyword.title()


def _collect_keywords(*entity_types: EntityType) -> set[str]:
    keywords: set[str] = set()
    for entity_type in entity_types:
        keywords.update(TYPE_KEYWORD_MAPPINGS[entity_type])
    return keywords


def _build_legacy_venue_labels() -> tuple[str, str, str]:
    venue_keyword = TYPE_KEYWORD_MAPPINGS[EntityType.VENUE][0]
    return (
        _legacy_keyword_label(venue_keyword),
        venue_keyword,
        venue_keyword.upper(),
    )


def _build_legacy_performer_labels() -> tuple[str, ...]:
    performer_keywords = _collect_keywords(EntityType.MUSICAL_PERFORMER, EntityType.PERFORMER)
    ordered_keywords = ("performer", "musician", "dj", "band")
    return tuple(
        _legacy_keyword_label(keyword)
        for keyword in ordered_keywords
        if keyword in performer_keywords
    )


VENUE_ENTITY_TYPE_LABELS = _build_legacy_venue_labels()
PERFORMER_ENTITY_TYPE_LABELS = _build_legacy_performer_labels()


def _track_unknown_entity_type(raw_type: str) -> None:
    _UNKNOWN_ENTITY_TYPE_TRACKER.track(raw_type)


def get_unknown_entity_type_counts() -> dict[str, int]:
    """Return a copy of bounded unknown type counters."""

    return _UNKNOWN_ENTITY_TYPE_TRACKER.snapshot()


def reset_unknown_entity_type_counts() -> None:
    """Reset unknown type counters."""

    _UNKNOWN_ENTITY_TYPE_TRACKER.reset()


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


@dataclass
class PosterResultBase:
    success: bool
    poster_id: str
    processing_time: float = 0.0
    error: str | None = None


__all__ = [
    "EntityType",
    "TYPE_KEYWORD_MAPPINGS",
    "VENUE_ENTITY_TYPE_LABELS",
    "PERFORMER_ENTITY_TYPE_LABELS",
    "PosterResultBase",
    "EntityNormalizationResult",
    "UnknownEntityTypeError",
    "normalize_entity_type",
    "get_unknown_entity_type_counts",
    "reset_unknown_entity_type_counts",
]
