"""
Venue Resolution Service - Orchestrates venue resolution and storage.

Purpose:
    Coordinates venue finding, resolution via venue providers, and storage.
    Acts as the main entry point for venue operations.

Responsibilities:
    - Orchestrate venue finding via VenueFinder
    - Resolve venues via Google Places
    - Store venue entities to database
    - Handle caching of venue lookup data

Design Principles:
    - SRP: Orchestration, resolution, and storage (closely coupled operations)
    - DIP: Accepts PlacesExtractor abstraction
    - Composition: Uses VenueFinder and VenueNameNormalizer for delegated work
"""

import json
import logging
from dataclasses import dataclass
from typing import Any

import asyncpg

from apps.pipeline.enrichment.protocols import PlacesExtractorProtocol
from apps.pipeline.enrichment.repositories.venue_repository import VenueRepository
from apps.pipeline.enrichment.services.venue_finder import VenueFinder
from apps.pipeline.enrichment.services.venue_name_normalizer import VenueNameNormalizer
from apps.pipeline.venues.venue_data_builder import build_venue_data
from apps.shared.locale_data import ALL_ARTICLES

logger = logging.getLogger(__name__)


# Constants for venue resolution
DEFAULT_VENUE_CONFIDENCE = 0.9

# Generic venue words that shouldn't be used for cache lookups (internationalized)
GENERIC_VENUE_WORDS = frozenset(
    {
        # English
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
        # Dutch
        "kroeg",
        "schouwburg",
        "podium",
        "zaal",
        # German
        "kneipe",
        "gasthaus",
        "wirtshaus",
        "bühne",
        "halle",
        # French
        "salle",
        "théâtre",
        "cabaret",
        "boîte",
        # Spanish
        "sala",
        "taberna",
        "local",
        "discoteca",
        # Italian
        "locale",
        "osteria",
        "trattoria",
        # Japanese
        "ライブハウス",
        "クラブ",
        "バー",
        # Korean
        "클럽",
        "바",
        "라이브홀",
    }
)

# Use all articles from all supported languages (imported at top of file)
VENUE_ARTICLES = ALL_ARTICLES


@dataclass
class VenueResolutionResult:
    """Result of venue resolution attempt."""

    venue_entity: dict[str, Any] | None
    venue_data: dict[str, Any] | None  # Provider-specific venue data
    source: str  # "vision", "fallback", "cache"


class VenueResolver:
    """
    Service for resolving and storing venue entities.

    Orchestrates the complete venue resolution flow:
    1. Find venue entity (delegated to VenueFinder)
    2. Resolve via venue lookup provider
    3. Store entity to database

    For venue finding and fallback extraction, delegates to VenueFinder.
    For name normalization, delegates to VenueNameNormalizer.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool | None,
        places_extractor: PlacesExtractorProtocol | None = None,
        repository: VenueRepository | None = None,
        finder: VenueFinder | None = None,
        normalizer: VenueNameNormalizer | None = None,
    ) -> None:
        """
        Initialize venue resolver.

        @param db_pool: Database connection pool
        @param places_extractor: Venue lookup extractor (optional)
        @param finder: VenueFinder instance for venue finding (optional, creates default if not provided)
        @param normalizer: VenueNameNormalizer instance for name normalization (optional, creates default if not provided)
        """
        self._db_pool = db_pool
        self._repository = repository or (VenueRepository(db_pool) if db_pool else None)
        self.places_extractor = places_extractor
        self._finder = finder or VenueFinder()
        self._normalizer = normalizer or VenueNameNormalizer()

    # =========================================================================
    # Database Helper Methods - DRY pattern for DB operations
    # =========================================================================

    async def _execute(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> str:
        """
        Execute a query and return status.

        @param query: SQL query with positional parameters
        @param args: Query parameters
        @return: Status string from execute
        """
        if conn is not None:
            return await conn.execute(query, *args)
        if not self._repository:
            raise ValueError("db_pool is required for database operations")
        return await self._repository.execute(query, *args)

    async def _fetch_one(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> asyncpg.Record | None:
        """
        Fetch a single row from the database.

        @param query: SQL query with positional parameters
        @param args: Query parameters
        @return: Single record or None
        """
        if conn is not None:
            return await conn.fetchrow(query, *args)
        if not self._repository:
            raise ValueError("db_pool is required for database operations")
        return await self._repository.fetch_one(query, *args)

    # =========================================================================
    # Delegated Methods - Forward to VenueFinder
    # =========================================================================

    def find_venue_entity(
        self,
        entities: list[dict[str, Any]],
        location_hint: str | None = None,
        poster_text: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Find venue entity from extracted entities.

        Delegates to VenueFinder for the actual finding logic.

        @param entities: List of extracted entities
        @param location_hint: User-provided location hint for disambiguation
        @param poster_text: Extracted poster text for validation
        @return: Venue entity dict or None
        """
        return self._finder.find_venue_entity(entities, location_hint, poster_text)

    def extract_venue_from_fallbacks(
        self,
        poster_text: str,
        user_urls: list[str] | None,
        website_url: str | None,
        location_hint: str | None,
    ) -> dict[str, Any] | None:
        """
        Fallback venue extraction when vision analysis doesn't find a venue.

        Delegates to VenueFinder for the actual extraction logic.

        @param poster_text: Extracted poster text
        @param user_urls: List of user-provided URLs
        @param website_url: Website URL to consider for fallback
        @param location_hint: User-provided location hint
        @return: Venue entity dict or None
        """
        return self._finder.extract_venue_from_fallbacks(
            poster_text, user_urls, website_url, location_hint
        )

    # =========================================================================
    # Delegated Methods - Forward to VenueNameNormalizer
    # =========================================================================

    def normalize_venue_name(self, name: str) -> str:
        """
        Normalize venue name for comparison.

        Delegates to VenueNameNormalizer.

        @param name: Raw venue name
        @return: Normalized lowercase venue name
        """
        return self._normalizer.normalize_venue_name(name)

    def extract_city_from_place(self, venue_result: dict[str, Any]) -> str | None:
        """
        Extract city name from venue result (provider-specific).

        Delegates to VenueNameNormalizer.

        @param venue_result: Venue result dict from provider
        @return: City name or None
        """
        return self._normalizer.extract_city_from_place(venue_result)

    # =========================================================================
    # Resolution Methods - Core responsibility
    # =========================================================================

    async def resolve_venue(
        self,
        venue_entity: dict[str, Any],
        location_hint: str | None,
        _poster_text: str = "",  # noqa: ARG002 - Reserved for future city extraction
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Resolve venue via provider lookup with dynamic location.

        @param venue_entity: Venue entity from vision extraction
        @param location_hint: Location hint for disambiguation
        @param _poster_text: Reserved for future city context extraction
        @param poster_id: Poster UUID for logging
        @param run_id: Run UUID for logging
        @param stage: Stage name for logging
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
            results = await self.places_extractor.search_places(
                query,
                max_results=1,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            if results and len(results) > 0:
                place = results[0]
                place_name = self._get_place_name(place)
                provider_label = self._get_provider_label()
                logger.info(
                    f"✅ Venue resolved via {provider_label}: '{venue_entity['name']}' → '{place_name}'"
                )
                return self._build_venue_result(place, venue_entity)
        except Exception as e:
            logger.warning(f"⚠️  Venue resolution failed for '{venue_entity['name']}': {e}")

        return None

    async def resolve_venue_with_fallback(
        self,
        all_venue_entities: list[dict[str, Any]],
        location_hint: str | None,
        poster_text: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> dict[str, Any] | None:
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

        sorted_venues = self._sort_venue_candidates(all_venue_entities)

        logger.info(
            f"   Trying venue resolution for {len(sorted_venues)} venue candidates "
            f"(sorted by importance_score)"
        )

        return await self._resolve_venue_candidates(
            sorted_venues,
            location_hint,
            poster_text,
            poster_id,
            run_id,
            stage,
        )

    def _sort_venue_candidates(self, venues: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Sort venue candidates by importance score, descending."""
        return sorted(venues, key=lambda e: e.get("importance_score", 0), reverse=True)

    async def _resolve_venue_candidates(
        self,
        sorted_venues: list[dict[str, Any]],
        location_hint: str | None,
        poster_text: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> dict[str, Any] | None:
        failure_reasons: list[str] = []
        total_candidates = len(sorted_venues)

        for i, venue_entity in enumerate(sorted_venues, 1):
            venue_name = venue_entity.get("name", "Unknown")
            importance_score = venue_entity.get("importance_score", 0)
            logger.info(
                f"   [{i}/{total_candidates}] Trying venue: {venue_name} "
                f"(importance_score: {importance_score:.2f})"
            )

            venue_data = await self.resolve_venue(
                venue_entity, location_hint, poster_text, poster_id, run_id, stage
            )

            if venue_data:
                logger.info(f"   ✅ Venue '{venue_name}' resolved successfully")
                return venue_data

            failure_reasons.append(
                f"'{venue_name}' resolution failed (no results from {self._get_provider_label()})"
            )
            logger.warning(f"   ⚠️  Venue '{venue_name}' resolution failed, trying next candidate")

        failure_summary = "; ".join(failure_reasons) if failure_reasons else "unknown reasons"
        logger.warning(
            f"   ⚠️  All {total_candidates} venue candidate(s) failed resolution. "
            f"Reasons: {failure_summary}. "
            f"Location hint: {location_hint or 'none'}."
        )
        return None

    # =========================================================================
    # Storage Methods - Core responsibility
    # =========================================================================

    async def store_venue_entity(
        self,
        poster_id: str,
        venue_entity: dict[str, Any],
        venue_data: dict[str, Any] | str | None,
        *,
        location_hint: str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """
        Store venue as entity for frontend queries.

        @param poster_id: UUID of poster
        @param venue_entity: Venue entity from vision extraction
        @param venue_data: Resolved venue data from provider (can be None)
        """
        normalized_venue_data, venue_name, venue_data_json = self._prepare_venue_storage(
            venue_entity,
            venue_data,
        )

        await self._upsert_venue_entity(
            poster_id,
            venue_name,
            venue_entity,
            venue_data_json,
            normalized_venue_data,
            location_hint=location_hint,
            conn=conn,
        )

        self._log_venue_storage(venue_name, normalized_venue_data)

    def _prepare_venue_storage(
        self,
        venue_entity: dict[str, Any],
        venue_data: dict[str, Any] | str | None,
    ) -> tuple[dict[str, Any] | None, str, str | None]:
        normalized_venue_data = self._normalize_venue_data(venue_data)
        venue_name = self._determine_venue_name(venue_entity, normalized_venue_data)
        venue_data_json = json.dumps(normalized_venue_data) if normalized_venue_data else None
        return normalized_venue_data, venue_name, venue_data_json

    async def _upsert_venue_entity(
        self,
        poster_id: str,
        venue_name: str,
        venue_entity: dict[str, Any],
        venue_data_json: str | None,
        normalized_venue_data: dict[str, Any] | None,
        *,
        location_hint: str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        # Clean up existing venue entities before inserting
        await self._delete_existing_venue_entities(
            poster_id,
            venue_name,
            venue_entity,
            normalized_venue_data,
            conn=conn,
        )

        # Check for existing entity and update or insert
        existing = await self._fetch_existing_venue_entity(poster_id, venue_name, conn=conn)

        if existing:
            await self._update_existing_venue_entity(
                existing,
                venue_entity,
                venue_data_json,
                conn=conn,
            )
        else:
            await self._insert_new_venue_entity(
                poster_id,
                venue_name,
                venue_entity,
                venue_data_json,
                venue_data=normalized_venue_data,
                location_hint=location_hint,
                conn=conn,
            )

    def _determine_venue_name(
        self, venue_entity: dict[str, Any], venue_data: dict[str, Any] | None
    ) -> str:
        """Determine the canonical venue name from entity or resolved data."""
        if isinstance(venue_data, dict):
            return venue_data.get("name", venue_entity["name"])
        return venue_entity["name"]

    def _normalize_venue_data(
        self, venue_data: dict[str, Any] | str | None
    ) -> dict[str, Any] | None:
        if isinstance(venue_data, dict):
            return venue_data
        if isinstance(venue_data, str):
            try:
                parsed = json.loads(venue_data)
            except json.JSONDecodeError as exc:
                logger.warning(
                    "Invalid venue_data JSON; ignoring venue_data: %s",
                    exc,
                    exc_info=True,
                )
                return None
            return parsed if isinstance(parsed, dict) else None
        return None

    async def _delete_existing_venue_entities(
        self,
        poster_id: str,
        venue_name: str,
        venue_entity: dict[str, Any],
        venue_data: dict[str, Any] | None,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Delete existing venue entities for this poster to avoid duplicates."""
        await self._execute(
            """
            DELETE FROM entities
            WHERE poster_id = $1 AND entity_type = $2 AND name = $3
            """,
            poster_id,
            "venue",
            venue_name,
            conn=conn,
        )

        # Also delete by vision name if different from resolved name
        if venue_data and venue_entity["name"] != venue_name:
            await self._execute(
                """
                DELETE FROM entities
                WHERE poster_id = $1 AND entity_type = $2 AND name = $3
                """,
                poster_id,
                "venue",
                venue_entity["name"],
                conn=conn,
            )

    async def _fetch_existing_venue_entity(
        self,
        poster_id: str,
        venue_name: str,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> asyncpg.Record | None:
        """Fetch existing venue entity for this poster if it exists."""
        return await self._fetch_one(
            """
            SELECT entity_id, google_places FROM entities
            WHERE poster_id = $1 AND entity_type = $2 AND name = $3
            LIMIT 1
            """,
            poster_id,
            "venue",
            venue_name,
            conn=conn,
        )

    def _log_venue_storage(self, venue_name: str, venue_data: dict[str, Any] | None) -> None:
        """Log venue storage result."""
        if venue_data:
            provider_label = venue_data.get("provider") or self._get_provider_label()
            logger.info(f"💾 Stored venue entity with {provider_label}: {venue_name}")
        else:
            logger.info(f"💾 Stored venue entity (no venue lookup): {venue_name}")

    async def _update_existing_venue_entity(
        self,
        existing: asyncpg.Record,
        venue_entity: dict[str, Any],
        venue_data_json: str | None,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Update existing venue entity."""
        if venue_data_json or existing["google_places"] is None:
            await self._execute(
                """
                UPDATE entities SET
                    confidence = $1,
                    google_places = COALESCE($2::jsonb, google_places),
                    enriched_at = NOW(),
                    updated_at = NOW()
                WHERE entity_id = $3
                """,
                venue_entity.get("confidence", DEFAULT_VENUE_CONFIDENCE),
                venue_data_json,
                existing["entity_id"],
                conn=conn,
            )
        else:
            await self._execute(
                """
                UPDATE entities SET
                    confidence = $1,
                    updated_at = NOW()
                WHERE entity_id = $2
                """,
                venue_entity.get("confidence", DEFAULT_VENUE_CONFIDENCE),
                existing["entity_id"],
                conn=conn,
            )

    async def _insert_new_venue_entity(
        self,
        poster_id: str,
        venue_name: str,
        venue_entity: dict[str, Any],
        venue_data_json: str | None,
        *,
        venue_data: dict[str, Any] | str | None = None,
        location_hint: str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Insert new venue entity with optional cache reuse."""
        # Check for cached venue data from other posters
        final_google_places = await self._get_cached_venue_data(
            venue_name,
            venue_data_json,
            location_hint=location_hint,
            venue_data=venue_data,
            conn=conn,
        )

        await self._execute(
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
            conn=conn,
        )

    async def _get_cached_venue_data(
        self,
        venue_name: str,
        venue_data_json: str | None,
        *,
        location_hint: str | None = None,
        venue_data: dict[str, Any] | str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> str | None:
        """
        Get cached venue data from other posters if available.

        Uses first-word matching for fuzzy venue name matching.
        """
        venue_words = venue_name.lower().split()
        first_word = venue_words[0] if venue_words else venue_name.lower()

        # Skip common articles (all languages) to get the actual venue name
        if first_word in VENUE_ARTICLES:
            first_word = venue_words[1] if len(venue_words) > 1 else first_word

        # Skip cache lookup for generic venue terms
        if first_word.lower() in GENERIC_VENUE_WORDS:
            logger.debug(
                f"⚠️  Skipping first-word cache lookup for generic venue term: '{first_word}'"
            )
            return venue_data_json

        # Look for cached venue where name starts with same first word
        city_hint = None
        if isinstance(venue_data, dict):
            city_hint = venue_data.get("city")
        if not city_hint and location_hint:
            city_hint = location_hint.split(",")[0].strip()

        cached_venue = await self._fetch_one(
            """
            SELECT google_places FROM entities
            WHERE entity_type = $1
              AND google_places IS NOT NULL
              AND (
                  LOWER(name) LIKE $2 || ' %'
                  OR LOWER(name) = $2
              )
              AND ($3::text IS NULL OR LOWER(google_places->>'city') = LOWER($3))
            ORDER BY enriched_at DESC
            LIMIT 1
            """,
            "venue",
            first_word,
            city_hint,
            conn=conn,
        )

        if cached_venue and cached_venue["google_places"]:
            cached_data = cached_venue["google_places"]
            if isinstance(cached_data, dict) and not self._cached_provider_matches(cached_data):
                return venue_data_json
            final = json.dumps(cached_data) if isinstance(cached_data, dict) else cached_data
            logger.info(
                f"📋 Reusing cached venue data for '{venue_name}' "
                f"(matched on first word: '{first_word}')"
            )
            return final

        return venue_data_json

    # =========================================================================
    # Helper Methods
    # =========================================================================

    def _get_provider_value(self) -> str | None:
        """Return provider identifier from extractor if available."""
        if not self.places_extractor:
            return None
        provider = getattr(self.places_extractor, "provider", None)
        if provider is None:
            return None
        if isinstance(provider, str):
            return provider
        return getattr(provider, "value", None) or str(provider)

    def _get_provider_label(self) -> str:
        """Human-readable provider label for logs."""
        return self._get_provider_value() or "venue lookup"

    def _cached_provider_matches(self, cached_data: dict[str, Any]) -> bool:
        """Check whether cached venue data matches current provider."""
        current_provider = self._get_provider_value()
        if not current_provider:
            return True
        cached_provider = cached_data.get("provider")
        if cached_provider:
            return cached_provider == current_provider
        return current_provider == "google_places"

    def _get_place_name(self, place: dict[str, Any]) -> str:
        """Extract display name from provider result."""
        display_name = place.get("displayName", {})
        if isinstance(display_name, dict):
            return display_name.get("text", "") or place.get("name", "")
        return str(display_name) or place.get("name", "")

    def _build_venue_result(
        self, place: dict[str, Any], venue_entity: dict[str, Any]
    ) -> dict[str, Any]:
        """Build venue result dict from provider data."""
        return build_venue_data(place, venue_entity, provider=self._get_provider_value())
