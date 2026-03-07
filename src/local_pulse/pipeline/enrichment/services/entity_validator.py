"""
Entity Validator Service - Single Responsibility: Entity Validation Rules.

Handles all validation logic for enriched entities:
- Content usefulness validation
- Title matching detection
- Spotify URL validation
- Spotify artist name matching
"""

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urlparse

from local_pulse.pipeline.enrichment.constants import (
    SPOTIFY_ID_MAX_LENGTH,
    SPOTIFY_ID_MIN_LENGTH,
)
from local_pulse.shared.constants import (
    MIN_NAME_LENGTH_FOR_SUBSTRING,
    NAME_OVERLAP_THRESHOLD,
)
from local_pulse.shared.url_validator import extract_id_from_url_prefix


class EntityValidator:
    """
    Entity validation service for enrichment filtering.

    Provides validation rules to filter out low-quality or irrelevant entities.
    Follows SRP - only handles validation, no enrichment or storage logic.
    """

    SPOTIFY_ARTIST_URL_PREFIX = "https://open.spotify.com/artist/"

    SPOTIFY_NAME_MATCH_THRESHOLD = 0.9
    SPOTIFY_NAME_NOISE_TOKENS = frozenset(
        {
            "dj",
            "mc",
            "the",
            "and",
            "&",
            "feat",
            "ft",
            "featuring",
        }
    )

    @staticmethod
    def _has_provider_url(enriched_data: dict[str, Any], provider_key: str) -> bool:
        provider_data = enriched_data.get(provider_key, {})
        if not isinstance(provider_data, dict):
            return False
        raw_url = provider_data.get("url")
        if isinstance(raw_url, str):
            return bool(raw_url.strip())
        return bool(raw_url)

    def has_useful_content(self, enriched_data: dict[str, Any]) -> bool:
        """
        Check if enriched content is useful based on having concrete data.

        Entities with reliable URLs (Spotify, website, social media, venue data)
        are considered useful. This keeps non-music entities in the pipeline.

        @param enriched_data: Enriched entity data dictionary
        @return: True if content has useful Spotify data
        """
        if any(
            self._has_provider_url(enriched_data, provider_key)
            for provider_key in ("spotify", "soundcloud")
        ):
            return True

        social_media = enriched_data.get("social_media", {})
        if isinstance(social_media, dict):
            for value in social_media.values():
                if isinstance(value, dict) and value.get("url"):
                    return True
                if isinstance(value, str) and value.startswith("http"):
                    return True

        google_places = enriched_data.get("google_places", {})
        if isinstance(google_places, dict) and (
            google_places.get("website")
            or google_places.get("websiteUri")
            or google_places.get("google_maps_uri")
            or google_places.get("formattedAddress")
            or google_places.get("address")
        ):
            return True

        known_urls = enriched_data.get("known_urls", {})
        if isinstance(known_urls, dict):
            for url in known_urls.values():
                if isinstance(url, str) and url.startswith("http"):
                    return True

        return False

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

    def is_spotify_artist_name_exact_match(self, entity_name: str, spotify_name: str) -> bool:
        """
        Check if Spotify artist name exactly matches entity name after normalization.

        @param entity_name: Entity name from vision
        @param spotify_name: Spotify artist name
        @return: True if normalized names match exactly
        """
        return self._is_provider_name_exact_match(entity_name, spotify_name)

    def is_soundcloud_name_exact_match(self, entity_name: str, soundcloud_name: str) -> bool:
        return self._is_provider_name_exact_match(entity_name, soundcloud_name)

    def is_spotify_artist_name_match(self, entity_name: str, spotify_name: str) -> bool:
        """
        Check if Spotify artist name is a strong match to the entity name.

        Uses normalized equality, token overlap, and similarity thresholds to avoid
        false positives from near-matches.

        @param entity_name: Entity name from vision
        @param spotify_name: Spotify artist name
        @return: True if names match closely enough to accept
        """
        return self._is_provider_name_match(entity_name, spotify_name)

    def get_spotify_name_confidence(self, entity_name: str, spotify_name: str) -> dict[str, Any]:
        return self._get_provider_name_confidence(entity_name, spotify_name)

    def is_soundcloud_name_match(self, entity_name: str, soundcloud_name: str) -> bool:
        return self._is_provider_name_match(entity_name, soundcloud_name)

    def is_valid_spotify_artist_url(self, url: str | None) -> bool:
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

    def is_valid_soundcloud_url(self, url: str | None) -> bool:
        if not url:
            return False
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False
        if parsed.netloc not in {"soundcloud.com", "www.soundcloud.com"}:
            return False
        return bool(parsed.path and parsed.path.strip("/"))

    def get_soundcloud_name_confidence(
        self, entity_name: str, soundcloud_name: str
    ) -> dict[str, Any]:
        return self._get_provider_name_confidence(entity_name, soundcloud_name)

    def _is_provider_name_exact_match(self, entity_name: str, provider_name: str) -> bool:
        normalized_entity = self._normalize_artist_name(entity_name)
        normalized_provider = self._normalize_artist_name(provider_name)
        if not normalized_entity or not normalized_provider:
            return False

        if normalized_entity == normalized_provider:
            return True

        return self._collapse_name(normalized_entity) == self._collapse_name(normalized_provider)

    def _is_provider_name_match(self, entity_name: str, provider_name: str) -> bool:
        normalized_entity = self._normalize_artist_name(entity_name)
        normalized_provider = self._normalize_artist_name(provider_name)

        if not normalized_entity or not normalized_provider:
            return False

        if normalized_entity == normalized_provider:
            return True

        collapsed_entity = self._collapse_name(normalized_entity)
        collapsed_provider = self._collapse_name(normalized_provider)
        if collapsed_entity == collapsed_provider:
            return True

        entity_tokens = self._tokenize_artist_name(normalized_entity)
        provider_tokens = self._tokenize_artist_name(normalized_provider)
        if entity_tokens and provider_tokens and self._tokens_match(entity_tokens, provider_tokens):
            return True

        similarity = self._name_similarity(collapsed_entity, collapsed_provider)
        if similarity < self.SPOTIFY_NAME_MATCH_THRESHOLD:
            return False

        if entity_tokens and provider_tokens:
            return bool(set(entity_tokens) & set(provider_tokens))

        return True

    def _get_provider_name_confidence(self, entity_name: str, provider_name: str) -> dict[str, Any]:
        if self._is_provider_name_exact_match(entity_name, provider_name):
            return {"label": "exact", "score": 1.0}
        if self._is_provider_name_match(entity_name, provider_name):
            return {"label": "strong", "score": 0.85}
        return {"label": "none", "score": 0.0}

    def _normalize_artist_name(self, name: str) -> str:
        """Normalize artist names for comparison (lowercase, strip diacritics, trim)."""
        normalized = name.lower().strip()
        normalized = "".join(
            c for c in unicodedata.normalize("NFD", normalized) if unicodedata.category(c) != "Mn"
        )
        normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized)
        return normalized.strip()

    @staticmethod
    def _collapse_name(normalized: str) -> str:
        """Collapse whitespace for exact/near-exact comparisons."""
        return normalized.replace(" ", "")

    def _tokenize_artist_name(self, normalized: str) -> list[str]:
        """Split normalized artist name into tokens, removing noise tokens when possible."""
        if not normalized:
            return []

        tokens = normalized.split()
        if len(tokens) <= 1:
            return tokens

        filtered = [token for token in tokens if token not in self.SPOTIFY_NAME_NOISE_TOKENS]
        return filtered or tokens

    def _tokens_match(self, entity_tokens: list[str], provider_tokens: list[str]) -> bool:
        """Check if token overlap is strong enough to count as a match."""
        entity_set = set(entity_tokens)
        provider_set = set(provider_tokens)
        if not entity_set or not provider_set:
            return False

        if entity_set.issubset(provider_set) or provider_set.issubset(entity_set):
            return True

        overlap_ratio = len(entity_set & provider_set) / max(len(entity_set), len(provider_set))
        return overlap_ratio >= NAME_OVERLAP_THRESHOLD

    @staticmethod
    def _name_similarity(entity: str, provider: str) -> float:
        """Return similarity ratio between two normalized names."""
        if not entity or not provider:
            return 0.0
        return SequenceMatcher(None, entity, provider).ratio()
