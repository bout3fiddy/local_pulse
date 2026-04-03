"""
Venue Finder Service - Single Responsibility for venue finding operations.

Purpose:
    Handles finding venue entities from extraction results and fallback sources.
    Does NOT handle resolution via external APIs or storage.

Responsibilities:
    - Find venue entities from organizer agent extraction results
    - Validate venue prominence in poster text
    - Extract venues from fallback sources (Instagram handles, URLs)

Design Principles:
    - SRP: Only handles venue finding/extraction, not resolution or storage
    - Pure Logic: Most methods are pure functions operating on data
"""

import logging
import re
from dataclasses import dataclass
from typing import Any

from local_pulse.shared.enrichment_constants import MIN_HANDLE_DOMAIN_LENGTH
from local_pulse.shared.entity_limits import MAX_CITY_NAME_LENGTH, MIN_CITY_NAME_LENGTH
from local_pulse.shared.entity_types import EntityType
from local_pulse.shared.url_validator import URLValidationError, extract_url_domain

logger = logging.getLogger(__name__)


# Constants for venue finding
TITLE_AREA_LINE_COUNT = 5
FALLBACK_CONFIDENCE = 0.7
FALLBACK_IMPORTANCE_SCORE = 0.5


@dataclass(frozen=True)
class FallbackVenueSignals:
    """Intermediate state for fallback venue extraction flow."""

    venue_handles: list[str]
    url_venues: list[str]
    matched_venue: str | None

    @property
    def from_handle(self) -> bool:
        return self.matched_venue is not None or bool(self.venue_handles)


class VenueFinder:
    """
    Service for finding venue entities from extracted data.

    Handles the venue finding flow:
    1. Find venue entity from organizer agent extraction
    2. Validate venue prominence in poster text
    3. Apply fallback extraction from handles/URLs if needed

    Does NOT handle resolution via Google Places or storage.
    """

    def find_venue_entity(
        self,
        entities: list[dict[str, Any]],
        location_hint: str | None = None,
        poster_text: str | None = None,
    ) -> dict[str, Any] | None:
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
    ) -> dict[str, Any] | None:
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

        title_area_lines, title_area = self._extract_title_area(poster_text)
        venue_in_title_area = venue_name in title_area

        if not venue_in_title_area:
            logger.warning(
                f"⚠️  Venue '{venue_entity['name']}' not found in title area "
                f"(first {len(title_area_lines)} lines)"
            )
            alternative = self._select_alternative_venue(
                all_venue_entities,
                title_area,
                current_score=venue_entity.get("importance_score", 0),
            )
            if alternative:
                logger.info(
                    f"📍 Found better venue candidate in title area: "
                    f"{alternative['name']} "
                    f"(importance_score: {alternative.get('importance_score', 0):.2f} vs "
                    f"{venue_entity.get('importance_score', 0):.2f})"
                )
                return alternative

            logger.warning(
                f"⚠️  No alternative venue found in title area. "
                f"Using '{venue_entity['name']}' despite low prominence."
            )
        else:
            logger.debug(f"✅ Venue '{venue_entity['name']}' validated: found in title area")

        return venue_entity

    def _extract_title_area(self, poster_text: str) -> tuple[list[str], str]:
        poster_lines = [line.strip() for line in poster_text.split("\n") if line.strip()]
        title_area_lines = poster_lines[:TITLE_AREA_LINE_COUNT]
        return title_area_lines, "\n".join(title_area_lines).lower()

    def _select_alternative_venue(
        self,
        all_venue_entities: list[dict[str, Any]],
        title_area: str,
        *,
        current_score: float,
    ) -> dict[str, Any] | None:
        alternative_venues = [
            e
            for e in all_venue_entities
            if EntityType.normalize(e.get("entity_type", "")).is_venue
            and e.get("name", "").lower().strip() in title_area
            and e.get("importance_score", 0) > current_score
        ]
        if not alternative_venues:
            return None
        alternative_venues.sort(key=lambda e: e.get("importance_score", 0), reverse=True)
        return alternative_venues[0]

    def extract_venue_from_fallbacks(
        self,
        poster_text: str,
        user_urls: list[str] | None,
        website_url: str | None,
        location_hint: str | None,
    ) -> dict[str, Any] | None:
        """
        Fallback venue extraction when organizer agent analysis doesn't find a venue.

        Tries:
        1. Instagram handles in poster text (e.g., @kapitaalutrecht)
        2. Domain names from user URLs (e.g., kapitaalutrecht.nl)
        3. Website URL domain (if available)

        @param poster_text: Extracted poster text
        @param user_urls: List of user-provided URLs
        @param website_url: Website URL to consider for fallback
        @param location_hint: User-provided location hint
        @return: Venue entity dict or None
        """
        signals = self._collect_fallback_signals(
            poster_text=poster_text or "",
            user_urls=user_urls,
            website_url=website_url,
        )
        return self._build_fallback_from_signals(signals, location_hint)

    def _collect_fallback_signals(
        self,
        *,
        poster_text: str,
        user_urls: list[str] | None,
        website_url: str | None,
    ) -> FallbackVenueSignals:
        venue_handles = self._extract_venue_handles(poster_text)
        url_venues = self._extract_url_venues(user_urls, website_url)
        matched_venue = self._match_handle_with_url(venue_handles, url_venues)
        return FallbackVenueSignals(
            venue_handles=venue_handles,
            url_venues=url_venues,
            matched_venue=matched_venue,
        )

    def _build_fallback_from_signals(
        self, signals: FallbackVenueSignals, location_hint: str | None
    ) -> dict[str, Any] | None:
        venue_name = self._determine_venue_name(
            signals.matched_venue,
            signals.venue_handles,
            signals.url_venues,
        )
        if not venue_name:
            return None
        return self._build_fallback_venue_entity(
            venue_name,
            location_hint,
            from_handle=signals.from_handle,
        )

    def _extract_venue_handles(self, poster_text: str) -> list[str]:
        """Extract Instagram handles that look venue-like from poster text."""
        instagram_pattern = re.compile(r"@([a-z0-9_]+)", re.IGNORECASE)
        handles = instagram_pattern.findall(poster_text.lower())

        # Filter handles that look venue-like
        return [
            handle
            for handle in handles
            if len(handle) > MIN_HANDLE_DOMAIN_LENGTH and not handle.startswith("user")
        ]

    def _extract_url_venues(
        self, user_urls: list[str] | None, website_url: str | None
    ) -> list[str]:
        """Extract venue names from URL domains."""
        url_venues = []
        all_urls = self._collect_candidate_urls(user_urls, website_url)
        for url in all_urls:
            domain_name = self._extract_domain_venue(url)
            if domain_name:
                url_venues.append(domain_name)

        return url_venues

    def _collect_candidate_urls(
        self, user_urls: list[str] | None, website_url: str | None
    ) -> list[str]:
        all_urls: list[str] = []
        if user_urls:
            all_urls.extend(user_urls)
        if website_url:
            all_urls.append(website_url)
        return all_urls

    def _extract_domain_venue(self, url: str) -> str | None:
        if not url:
            return None

        try:
            domain = extract_url_domain(url)
        except URLValidationError as exc:
            logger.debug("Failed to parse URL %s: %s", url, exc)
            return None

        domain_name = domain.replace("www.", "").split(".")[0]
        if len(domain_name) <= MIN_HANDLE_DOMAIN_LENGTH:
            return None
        return domain_name

    def _match_handle_with_url(self, venue_handles: list[str], url_venues: list[str]) -> str | None:
        """Match Instagram handles with URL domains for stronger signal."""
        for handle in venue_handles:
            for url_venue in url_venues:
                if handle.lower() in url_venue.lower() or url_venue.lower() in handle.lower():
                    return handle
        return None

    def _determine_venue_name(
        self,
        matched_venue: str | None,
        venue_handles: list[str],
        url_venues: list[str],
    ) -> str | None:
        """Determine venue name from available sources."""
        if matched_venue:
            return matched_venue
        elif venue_handles:
            return venue_handles[0]
        elif url_venues:
            return url_venues[0]
        return None

    def _build_fallback_venue_entity(
        self,
        venue_name: str,
        location_hint: str | None,
        *,
        from_handle: bool,
    ) -> dict[str, Any]:
        """Build venue entity from fallback extraction."""
        # Clean and format venue name
        venue_name_clean = venue_name.replace("_", " ").title()

        # Extract city from location_hint
        city_from_hint = None
        if location_hint:
            hint_clean = location_hint.strip()
            if MIN_CITY_NAME_LENGTH < len(hint_clean) < MAX_CITY_NAME_LENGTH:
                city_from_hint = hint_clean

        if city_from_hint and city_from_hint.lower() not in venue_name_clean.lower():
            final_venue_name = f"{venue_name_clean} {city_from_hint}"
        else:
            final_venue_name = venue_name_clean

        source = "Instagram handle" if from_handle else "URL domain"
        logger.info(
            f"🔄 Fallback venue extraction: '{venue_name}' → '{final_venue_name}' (from {source})"
        )

        return {
            "name": final_venue_name,
            "entity_type": "venue",
            "confidence": FALLBACK_CONFIDENCE,
            "importance_score": FALLBACK_IMPORTANCE_SCORE,
            "insights": f"Extracted from {source} via fallback logic",
            "search_query": final_venue_name,
        }
