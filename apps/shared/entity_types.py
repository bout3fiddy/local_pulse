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
from enum import Enum

logger = logging.getLogger(__name__)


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
    @ivar EVENT: Event series, festivals, promoter brands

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

    # Events and series
    EVENT = "event"

    # Fallback
    UNKNOWN = "unknown"

    @classmethod
    def normalize(cls, raw_type: str) -> "EntityType":
        """
        Normalize freeform entity type string to standard enum.

        Handles all 76+ variations currently in the database from legacy
        LLM outputs that didn't have constrained entity types.

        Examples:
            >>> EntityType.normalize("Venue")
            <EntityType.VENUE: 'venue'>
            >>> EntityType.normalize("musician/band")
            <EntityType.BAND: 'band'>
            >>> EntityType.normalize("DJ/Performer")
            <EntityType.DJ: 'dj'>

        @type raw_type: str
        @param raw_type: Raw entity type string from vision/enrichment

        @rtype: EntityType
        @return: Normalized EntityType enum value
        """
        if not raw_type:
            return cls.UNKNOWN

        # Normalize to lowercase for matching
        normalized = raw_type.lower().strip()

        # Venue variations
        # Examples: venue, Venue, Venue/Location, venue/brand, Location, club, bar, etc.
        if any(
            keyword in normalized
            for keyword in [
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
            ]
        ):
            return cls.VENUE

        # Musical Performer variations (consolidates band, dj, musician)
        # Examples: band, Band, DJ, musician, Musician/Band, ensemble, musical performer, etc.
        if any(
            keyword in normalized
            for keyword in [
                "band",
                "dj",
                "musician",
                "musical",
                "ensemble",
                "rapper",
                "singer",
                "vocalist",
                "mc",
            ]
        ):
            return cls.MUSICAL_PERFORMER

        # Visual Artist variations (consolidates performer, artist, illustrator)
        # Examples: performer, artist, illustrator, designer, photographer, etc.
        if any(
            keyword in normalized
            for keyword in [
                "performer",
                "artist",
                "illustrator",
                "designer",
                "photographer",
                "visual",
                "creator",
                "act",
            ]
        ):
            return cls.VISUAL_ARTIST

        # Organization variations (consolidates organization, collective, sponsor)
        # Examples: organization, collective, NGO, sponsor, funder, foundation, etc.
        if any(
            keyword in normalized
            for keyword in [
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
            ]
        ):
            return cls.ORGANIZATION

        # Event variations
        # Examples: event, festival, series, program, promoter, brand, etc.
        if any(
            keyword in normalized
            for keyword in [
                "event",
                "festival",
                "series",
                "program",
                "promoter",
                "brand",
                "presenter",
                "organizer",
            ]
        ):
            return cls.EVENT

        # Fallback for unrecognized types
        logger.warning(f"Unknown entity type encountered: '{raw_type}' - defaulting to UNKNOWN")
        return cls.UNKNOWN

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


# Export for easy imports
__all__ = ["EntityType"]
