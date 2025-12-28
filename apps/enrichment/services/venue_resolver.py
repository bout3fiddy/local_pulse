"""
Venue Resolution Service - Single Responsibility for venue-related operations.

Purpose:
    Handles all venue finding, validation, resolution, and storage operations.
    Extracted from PreEnrichmentProcessor to follow SRP.

Responsibilities:
    - Find venue entities from vision extraction results
    - Validate venue prominence in poster text
    - Extract venues from fallback sources (Instagram handles, URLs)
    - Resolve venues via Google Places
    - Store venue entities to database

Design Principles:
    - SRP: Only handles venue-related operations
    - DIP: Accepts GooglePlacesExtractor abstraction
    - OCP: New venue resolution strategies can be added without modification
"""

import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlparse

import asyncpg

from apps.shared.constants import (
    MAX_CITY_NAME_LENGTH,
    MIN_CITY_NAME_LENGTH,
    MIN_HANDLE_DOMAIN_LENGTH,
    MIN_WORD_LENGTH,
)
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)


# Constants for venue resolution
TITLE_AREA_LINE_COUNT = 5
FALLBACK_CONFIDENCE = 0.7
FALLBACK_IMPORTANCE_SCORE = 0.5
DEFAULT_VENUE_CONFIDENCE = 0.9

# Generic venue words that shouldn't be used for cache lookups
GENERIC_VENUE_WORDS = frozenset(
    {
        "cafe",
        "café",
        "bar",
        "restaurant",
        "hotel",
        "theater",
        "theatre",
        "club",
        "hall",
        "venue",
        "pub",
        "tavern",
        "lounge",
        "bistro",
    }
)

# Dutch articles to skip when extracting main venue word
DUTCH_ARTICLES = frozenset({"de", "het", "'t", "een"})


@dataclass
class VenueResolutionResult:
    """Result of venue resolution attempt."""

    venue_entity: Optional[dict[str, Any]]
    venue_data: Optional[dict[str, Any]]  # Google Places data
    source: str  # "vision", "fallback", "cache"


class VenueResolver:
    """
    Service for finding, validating, and resolving venue entities.

    Handles the complete venue resolution flow:
    1. Find venue entity from vision extraction
    2. Validate venue prominence in poster text
    3. Apply fallback extraction if needed
    4. Resolve via Google Places
    5. Store entity to database
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        places_extractor: Optional[Any] = None,
    ):
        """
        Initialize venue resolver.

        @param db_pool: Database connection pool
        @param places_extractor: Google Places extractor (optional)
        """
        self.db_pool = db_pool
        self.places_extractor = places_extractor

    def find_venue_entity(
        self,
        entities: list[dict[str, Any]],
        location_hint: Optional[str] = None,
        poster_text: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Find venue entity from extracted entities.

        Prefers venue matching location_hint if provided.
        Validates venue prominence in poster text to avoid selecting secondary mentions.

        @param entities: List of extracted entities
        @param location_hint: User-provided location hint for disambiguation
        @param poster_text: Extracted poster text for validation
        @return: Venue entity dict or None
        """
        venue_entities = [
            e for e in entities if EntityType.normalize(e.get("entity_type", "")).is_venue
        ]

        if not venue_entities:
            return None

        # Sort by importance_score (highest first)
        venue_entities.sort(key=lambda e: e.get("importance_score", 0), reverse=True)

        # If location_hint provided, prefer venue matching it
        if location_hint:
            hint_lower = location_hint.lower()
            for entity in venue_entities:
                entity_name_lower = entity.get("name", "").lower()
                if hint_lower in entity_name_lower or entity_name_lower in hint_lower:
                    logger.info(f"📍 Found venue matching location_hint: {entity.get('name')}")
                    if poster_text:
                        validated = self._validate_venue_prominence(
                            entity, poster_text, venue_entities
                        )
                        if validated:
                            return validated
                    return entity

        # Validate primary venue (highest importance_score) if poster_text available
        primary_venue = venue_entities[0]
        if poster_text:
            validated = self._validate_venue_prominence(primary_venue, poster_text, venue_entities)
            if validated:
                return validated

        return primary_venue

    def _validate_venue_prominence(
        self,
        venue_entity: dict[str, Any],
        poster_text: str,
        all_venue_entities: list[dict[str, Any]],
    ) -> Optional[dict[str, Any]]:
        """
        Validate that extracted venue appears prominently in poster text.

        If venue name only appears in body text (not near title),
        check if there's a better venue candidate with higher prominence.

        @param venue_entity: Venue entity to validate
        @param poster_text: Extracted poster text
        @param all_venue_entities: All venue entities for fallback
        @return: Validated venue entity or alternative if found
        """
        venue_name = venue_entity.get("name", "").lower().strip()
        if not venue_name:
            return venue_entity

        poster_lines = [line.strip() for line in poster_text.split("\n") if line.strip()]

        # Check if venue appears in first N lines (title area)
        title_area_lines = poster_lines[:TITLE_AREA_LINE_COUNT]
        title_area = "\n".join(title_area_lines).lower()

        venue_in_title_area = venue_name in title_area

        if not venue_in_title_area:
            logger.warning(
                f"⚠️  Venue '{venue_entity['name']}' not found in title area "
                f"(first {len(title_area_lines)} lines)"
            )

            # Look for other venues with higher importance_score that ARE in title area
            alternative_venues = [
                e
                for e in all_venue_entities
                if EntityType.normalize(e.get("entity_type", "")).is_venue
                and e.get("name", "").lower().strip() in title_area
                and e.get("importance_score", 0) > venue_entity.get("importance_score", 0)
            ]

            if alternative_venues:
                alternative_venues.sort(key=lambda e: e.get("importance_score", 0), reverse=True)
                logger.info(
                    f"📍 Found better venue candidate in title area: "
                    f"{alternative_venues[0]['name']} "
                    f"(importance_score: {alternative_venues[0].get('importance_score', 0):.2f} vs "
                    f"{venue_entity.get('importance_score', 0):.2f})"
                )
                return alternative_venues[0]
            else:
                logger.warning(
                    f"⚠️  No alternative venue found in title area. "
                    f"Using '{venue_entity['name']}' despite low prominence."
                )
        else:
            logger.debug(f"✅ Venue '{venue_entity['name']}' validated: found in title area")

        return venue_entity

    def extract_venue_from_fallbacks(
        self,
        poster_text: str,
        user_urls: Optional[list[str]],
        website_url: Optional[str],
        location_hint: Optional[str],
    ) -> Optional[dict[str, Any]]:
        """
        Fallback venue extraction when vision analysis doesn't find a venue.

        Tries:
        1. Instagram handles in poster text (e.g., @kapitaalutrecht)
        2. Domain names from user URLs (e.g., kapitaalutrecht.nl)
        3. QR-detected URL domain

        @param poster_text: Extracted poster text
        @param user_urls: List of user-provided URLs
        @param website_url: QR-detected website URL
        @param location_hint: User-provided location hint
        @return: Venue entity dict or None
        """
        if not poster_text:
            poster_text = ""

        # Step 1: Extract Instagram handles from poster text
        instagram_pattern = re.compile(r"@([a-z0-9_]+)", re.IGNORECASE)
        handles = instagram_pattern.findall(poster_text.lower())

        # Filter handles that look venue-like
        venue_handles = [
            handle
            for handle in handles
            if len(handle) > MIN_HANDLE_DOMAIN_LENGTH and not handle.startswith("user")
        ]

        # Step 2: Extract venue from URL domains
        url_venues = []
        all_urls = []
        if user_urls:
            all_urls.extend(user_urls)
        if website_url:
            all_urls.append(website_url)

        for url in all_urls:
            if not url:
                continue
            try:
                parsed = urlparse(url)
                domain = parsed.netloc or parsed.path.split("/")[0]
                domain = domain.replace("www.", "")
                domain_parts = domain.split(".")
                if domain_parts:
                    domain_name = domain_parts[0]
                    if len(domain_name) > MIN_HANDLE_DOMAIN_LENGTH:
                        url_venues.append(domain_name)
            except Exception as e:
                logger.debug(f"Failed to parse URL {url}: {e}")
                continue

        # Step 3: Match handles with URLs (strong signal)
        matched_venue = None
        for handle in venue_handles:
            for url_venue in url_venues:
                if handle.lower() in url_venue.lower() or url_venue.lower() in handle.lower():
                    matched_venue = handle
                    break
            if matched_venue:
                break

        # Step 4: Extract venue name from handle or URL
        venue_name = None

        # Extract city from location_hint
        city_from_hint = None
        if location_hint:
            hint_clean = location_hint.strip()
            if MIN_CITY_NAME_LENGTH < len(hint_clean) < MAX_CITY_NAME_LENGTH:
                city_from_hint = hint_clean

        if matched_venue:
            venue_name = matched_venue
        elif venue_handles:
            venue_name = venue_handles[0]
        elif url_venues:
            venue_name = url_venues[0]

        if not venue_name:
            return None

        # Step 5: Clean and format venue name
        venue_name_clean = venue_name.replace("_", " ").title()

        if city_from_hint and city_from_hint.lower() not in venue_name_clean.lower():
            final_venue_name = f"{venue_name_clean} {city_from_hint}"
        else:
            final_venue_name = venue_name_clean

        logger.info(
            f"🔄 Fallback venue extraction: '{venue_name}' → '{final_venue_name}' "
            f"(from {'handle' if matched_venue or venue_handles else 'URL'})"
        )

        return {
            "name": final_venue_name,
            "entity_type": "venue",
            "confidence": FALLBACK_CONFIDENCE,
            "importance_score": FALLBACK_IMPORTANCE_SCORE,
            "insights": f"Extracted from {'Instagram handle' if matched_venue or venue_handles else 'URL domain'} via fallback logic",
            "search_query": final_venue_name,
        }

    async def resolve_venue(
        self,
        venue_entity: dict[str, Any],
        location_hint: Optional[str],
        _poster_text: str = "",  # noqa: ARG002 - Reserved for future city extraction
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Resolve venue via Google Places with dynamic location.

        @param venue_entity: Venue entity from vision extraction
        @param location_hint: Location hint for disambiguation
        @param _poster_text: Reserved for future city context extraction
        @return: Resolved venue data or None
        """
        if not self.places_extractor:
            return None

        query = venue_entity["name"]

        # Add location context for better disambiguation
        if location_hint:
            query = f"{venue_entity['name']} {location_hint}"
            logger.debug(f"   Using location context in query: {location_hint}")

        try:
            results = self.places_extractor.search_places(
                query,
                max_results=1,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            if results and len(results) > 0:
                place = results[0]
                place_name = self._get_place_name(place)
                logger.info(
                    f"✅ Venue resolved via Google Places: '{venue_entity['name']}' → '{place_name}'"
                )
                return self._build_venue_result(place, venue_entity)
        except Exception as e:
            logger.warning(f"⚠️  Venue resolution failed for '{venue_entity['name']}': {e}")

        return None

    async def resolve_venue_with_fallback(
        self,
        all_venue_entities: list[dict[str, Any]],
        location_hint: Optional[str],
        poster_text: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> Optional[dict[str, Any]]:
        """
        Try venue resolution with fallback to alternatives if primary fails.

        Sorts venues by importance_score and tries each until one succeeds.

        @param all_venue_entities: All venue entities from vision extraction
        @param location_hint: Location hint for disambiguation
        @param poster_text: Extracted poster text for validation
        @param poster_id: Poster UUID for logging
        @param run_id: Run UUID for logging
        @param stage: Stage name for logging
        @return: Resolved venue data or None
        """
        if not all_venue_entities:
            return None

        sorted_venues = sorted(
            all_venue_entities, key=lambda e: e.get("importance_score", 0), reverse=True
        )

        logger.info(
            f"   Trying venue resolution for {len(sorted_venues)} venue candidates "
            f"(sorted by importance_score)"
        )

        failure_reasons = []
        for i, venue_entity in enumerate(sorted_venues, 1):
            venue_name = venue_entity.get("name", "Unknown")
            importance_score = venue_entity.get("importance_score", 0)
            logger.info(
                f"   [{i}/{len(sorted_venues)}] Trying venue: {venue_name} "
                f"(importance_score: {importance_score:.2f})"
            )

            venue_data = await self.resolve_venue(
                venue_entity, location_hint, poster_text, poster_id, run_id, stage
            )

            if venue_data:
                logger.info(f"   ✅ Venue '{venue_name}' resolved successfully")
                return venue_data
            else:
                failure_reasons.append(
                    f"'{venue_name}' resolution failed (no results from Google Places)"
                )
                logger.warning(
                    f"   ⚠️  Venue '{venue_name}' resolution failed, trying next candidate"
                )

        failure_summary = "; ".join(failure_reasons) if failure_reasons else "unknown reasons"
        logger.warning(
            f"   ⚠️  All {len(sorted_venues)} venue candidate(s) failed resolution. "
            f"Reasons: {failure_summary}. "
            f"Location hint: {location_hint or 'none'}."
        )
        return None

    async def store_venue_entity(
        self,
        poster_id: str,
        venue_entity: dict[str, Any],
        venue_data: Optional[dict[str, Any]],
    ) -> None:
        """
        Store venue as entity for frontend queries.

        @param poster_id: UUID of poster
        @param venue_entity: Venue entity from vision extraction
        @param venue_data: Resolved venue data from Google Places (can be None)
        """
        async with self.db_pool.acquire() as conn:
            venue_name = (
                venue_data.get("name", venue_entity["name"]) if venue_data else venue_entity["name"]
            )
            google_places_json = json.dumps(venue_data) if venue_data else None

            # Delete existing venue entity for this poster with the same name
            await conn.execute(
                """
                DELETE FROM entities
                WHERE poster_id = $1 AND entity_type = $2 AND name = $3
                """,
                poster_id,
                "venue",
                venue_name,
            )

            # Also delete by vision name if different
            if venue_data and venue_entity["name"] != venue_name:
                await conn.execute(
                    """
                    DELETE FROM entities
                    WHERE poster_id = $1 AND entity_type = $2 AND name = $3
                    """,
                    poster_id,
                    "venue",
                    venue_entity["name"],
                )

            # Check if this poster already has a venue entity with this name
            existing_for_poster = await conn.fetchrow(
                """
                SELECT entity_id, google_places FROM entities
                WHERE poster_id = $1 AND entity_type = $2 AND name = $3
                """,
                poster_id,
                "venue",
                venue_name,
            )

            if existing_for_poster:
                await self._update_existing_venue_entity(
                    conn, existing_for_poster, venue_entity, google_places_json
                )
            else:
                await self._insert_new_venue_entity(
                    conn, poster_id, venue_name, venue_entity, google_places_json
                )

        if venue_data:
            logger.info(f"💾 Stored venue entity with Google Places: {venue_name}")
        else:
            logger.info(f"💾 Stored venue entity (no Google Places): {venue_name}")

    async def _update_existing_venue_entity(
        self,
        conn: asyncpg.Connection,
        existing: asyncpg.Record,
        venue_entity: dict[str, Any],
        google_places_json: Optional[str],
    ) -> None:
        """Update existing venue entity."""
        if google_places_json or existing["google_places"] is None:
            await conn.execute(
                """
                UPDATE entities SET
                    confidence = $1,
                    google_places = COALESCE($2::jsonb, google_places),
                    enriched_at = NOW(),
                    updated_at = NOW()
                WHERE entity_id = $3
                """,
                venue_entity.get("confidence", DEFAULT_VENUE_CONFIDENCE),
                google_places_json,
                existing["entity_id"],
            )
        else:
            await conn.execute(
                """
                UPDATE entities SET
                    confidence = $1,
                    updated_at = NOW()
                WHERE entity_id = $2
                """,
                venue_entity.get("confidence", DEFAULT_VENUE_CONFIDENCE),
                existing["entity_id"],
            )

    async def _insert_new_venue_entity(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        venue_name: str,
        venue_entity: dict[str, Any],
        google_places_json: Optional[str],
    ) -> None:
        """Insert new venue entity with optional cache reuse."""
        # Check for cached Google Places data from other posters
        final_google_places = await self._get_cached_google_places(
            conn, venue_name, google_places_json
        )

        await conn.execute(
            """
            INSERT INTO entities (
                poster_id, name, entity_type, confidence,
                google_places, enriched_at
            ) VALUES ($1, $2, $3, $4, $5, NOW())
            """,
            poster_id,
            venue_name,
            "venue",
            venue_entity.get("confidence", DEFAULT_VENUE_CONFIDENCE),
            final_google_places,
        )

    async def _get_cached_google_places(
        self,
        conn: asyncpg.Connection,
        venue_name: str,
        google_places_json: Optional[str],
    ) -> Optional[str]:
        """
        Get cached Google Places data from other posters if available.

        Uses first-word matching for fuzzy venue name matching.
        """
        venue_words = venue_name.lower().split()
        first_word = venue_words[0] if venue_words else venue_name.lower()

        # Skip common articles to get the actual venue name
        if first_word in DUTCH_ARTICLES:
            first_word = venue_words[1] if len(venue_words) > 1 else first_word

        # Skip cache lookup for generic venue terms
        if first_word.lower() in GENERIC_VENUE_WORDS:
            logger.debug(
                f"⚠️  Skipping first-word cache lookup for generic venue term: '{first_word}'"
            )
            return google_places_json

        # Look for cached venue where name starts with same first word
        cached_venue = await conn.fetchrow(
            """
            SELECT google_places FROM entities
            WHERE entity_type = $1
              AND google_places IS NOT NULL
              AND (
                  LOWER(name) LIKE $2 || ' %'
                  OR LOWER(name) = $2
              )
            ORDER BY enriched_at DESC
            LIMIT 1
            """,
            "venue",
            first_word,
        )

        if cached_venue and cached_venue["google_places"]:
            cached_data = cached_venue["google_places"]
            final = json.dumps(cached_data) if isinstance(cached_data, dict) else cached_data
            logger.info(
                f"📋 Reusing cached Google Places data for venue '{venue_name}' "
                f"(matched on first word: '{first_word}')"
            )
            return final

        return google_places_json

    def normalize_venue_name(self, name: str) -> str:
        """
        Normalize venue name for comparison.

        Removes punctuation, extra whitespace, and diacritics.
        """
        normalized = name.lower().strip()
        normalized = re.sub(r'[!?.\'"]+', "", normalized)

        # Strip diacritics (é → e, ñ → n, etc.)
        normalized = "".join(
            c for c in unicodedata.normalize("NFD", normalized) if unicodedata.category(c) != "Mn"
        )

        normalized = re.sub(r"\s+", " ", normalized)
        return normalized.strip()

    def _get_place_name(self, place: dict[str, Any]) -> str:
        """Extract display name from Google Places result."""
        display_name = place.get("displayName", {})
        if isinstance(display_name, dict):
            return display_name.get("text", "") or place.get("name", "")
        return str(display_name) or place.get("name", "")

    def _build_venue_result(
        self, place: dict[str, Any], venue_entity: dict[str, Any]
    ) -> dict[str, Any]:
        """Build venue result dict from Google Places data."""
        display_name = place.get("displayName", {})
        if isinstance(display_name, dict):
            name = display_name.get("text", venue_entity["name"])
        else:
            name = str(display_name) or venue_entity["name"]

        return {
            "name": name,
            "address": place.get("address") or place.get("formattedAddress"),
            "rating": place.get("rating"),
            "google_maps_uri": place.get("googleMapsUri") or place.get("google_maps_uri"),
            "phone": place.get("internationalPhoneNumber") or place.get("phone_international"),
            "website": place.get("websiteUri") or place.get("website"),
            "addressComponents": place.get("addressComponents", [])
            or place.get("address_components", []),
            "editorial_summary": (
                place.get("editorialSummary", {}).get("text", "")
                if isinstance(place.get("editorialSummary"), dict)
                else (place.get("editorial_summary") or "")
            ),
            "user_rating_count": place.get("userRatingCount") or place.get("user_rating_count"),
        }

    def extract_city_from_place(self, venue_result: dict[str, Any]) -> Optional[str]:
        """
        Extract city name from venue result (Google Places).

        @param venue_result: Venue result dict from Google Places
        @return: City name or None
        """
        address_components = venue_result.get("addressComponents", []) or venue_result.get(
            "address_components", []
        )
        if address_components:
            for component in address_components:
                types = component.get("types", [])
                if isinstance(types, list) and "locality" in types:
                    city = (
                        component.get("longText")
                        or component.get("longName")
                        or component.get("long_name")
                    )
                    if city:
                        return city

        # Try parsing from formatted address
        address = venue_result.get("address", "") or venue_result.get("formattedAddress", "")
        if address:
            parts = [p.strip() for p in address.split(",")]
            parts_to_check = parts[:-1] if len(parts) > 1 else parts
            for part in reversed(parts_to_check):
                words = part.split()
                if any(any(c.isdigit() for c in word) for word in words):
                    continue
                if words and words[0].isdigit():
                    continue
                if len(part) <= MIN_WORD_LENGTH:
                    continue
                if MIN_CITY_NAME_LENGTH < len(part) < MAX_CITY_NAME_LENGTH:
                    return part

        return None
