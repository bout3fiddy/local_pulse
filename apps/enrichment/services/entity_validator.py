"""
Entity Validator Service - Single Responsibility: Entity Validation Rules.

Handles all validation logic for enriched entities:
- Content usefulness validation
- Title matching detection
- Spotify URL validation
"""

from typing import Any

from apps.shared.constants import (
    MIN_DESCRIPTION_LENGTH,
    MIN_NAME_LENGTH_FOR_SUBSTRING,
    NAME_OVERLAP_THRESHOLD,
    SPOTIFY_ID_MAX_LENGTH,
    SPOTIFY_ID_MIN_LENGTH,
)
from apps.shared.url_validator import extract_id_from_url_prefix


class EntityValidator:
    """
    Entity validation service for enrichment filtering.

    Provides validation rules to filter out low-quality or irrelevant entities.
    Follows SRP - only handles validation, no enrichment or storage logic.
    """

    SPOTIFY_ARTIST_URL_PREFIX = "https://open.spotify.com/artist/"

    def has_useful_content(self, enriched_data: dict[str, Any]) -> bool:
        """
        Check if enriched content is useful based on having concrete data.

        Entities with a valid Spotify profile, a rich description, or companion data
        (social media, Google Places) are considered useful. This keeps Stage 3
        alive for local culture even when Spotify is absent.

        @param enriched_data: Enriched entity data dictionary
        @return: True if content has useful Spotify data
        """
        if enriched_data.get("spotify", {}).get("url"):
            return True

        description = enriched_data.get("description", "")
        if isinstance(description, str) and len(description.strip()) >= MIN_DESCRIPTION_LENGTH:
            return True

        if self._has_social_media(enriched_data.get("social_media", {})):
            return True

        return self._has_google_places(enriched_data.get("google_places", {}))

    @staticmethod
    def _has_social_media(social_media: dict[str, Any]) -> bool:
        if not isinstance(social_media, dict):
            return False
        keys = ("website", "instagram", "facebook", "bandcamp", "soundcloud")
        return any(bool(social_media.get(key)) for key in keys)

    @staticmethod
    def _has_google_places(places: dict[str, Any]) -> bool:
        if not isinstance(places, dict):
            return False
        return bool(
            places.get("google_maps_uri")
            or places.get("website")
            or places.get("name")
            or places.get("formattedAddress")
        )

    def is_title_match(self, entity_name: str, event_title: str) -> bool:
        """
        Check if entity name essentially matches the event title (low enrichment value).

        Entities that match the event title add no enrichment value since they're
        just repeating the event name.

        @param entity_name: Entity name to check
        @param event_title: Event title to match against
        @return: True if entity should be filtered (matches title)
        """
        name_lower = entity_name.lower().strip()
        title_lower = event_title.lower().strip()

        if not name_lower or not title_lower:
            return False

        if name_lower == title_lower:
            return True

        if len(name_lower) > MIN_NAME_LENGTH_FOR_SUBSTRING and (
            name_lower in title_lower or title_lower in name_lower
        ):
            overlap_ratio = min(len(name_lower), len(title_lower)) / max(
                len(name_lower), len(title_lower)
            )
            if overlap_ratio > NAME_OVERLAP_THRESHOLD:
                return True

        return False

    def is_valid_spotify_artist_url(self, url: str) -> bool:
        """
        Validate that a URL is a properly formatted Spotify artist URL.

        Valid format: https://open.spotify.com/artist/[22-char-base62-id]
        Spotify artist IDs are alphanumeric, typically 22 characters.

        Rejects:
        - Slugs instead of IDs (e.g., /artist/stranded)
        - Missing IDs
        - Wrong domain

        @param url: URL to validate
        @return: True if URL is a valid Spotify artist URL
        """
        if not url:
            return False

        if not url.startswith(self.SPOTIFY_ARTIST_URL_PREFIX):
            return False

        artist_id = extract_id_from_url_prefix(url, self.SPOTIFY_ARTIST_URL_PREFIX)

        if (
            not artist_id
            or len(artist_id) < SPOTIFY_ID_MIN_LENGTH
            or len(artist_id) > SPOTIFY_ID_MAX_LENGTH
        ):
            return False

        return artist_id.isalnum()
