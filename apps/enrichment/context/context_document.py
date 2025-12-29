"""
Context Document Builder - The Single Source of Truth

Purpose:
    Builds and maintains a comprehensive Context Document that combines all
    information sources about a poster/event into a single, LLM-digestible
    document that any downstream agent can use.

Design Philosophy:
    The Context Document is THE source of truth for any enrichment operation.
    It should contain enough information for any LLM agent to understand:
    - What event is being advertised
    - Who is involved (performers, venues, organizers)
    - When and where it happens
    - What type of event it is
    - Any additional context from external sources

Structure:
    The Context Document is a structured text document with clear sections:
    1. EVENT SUMMARY - Quick overview of the event
    2. POSTER TEXT - Raw OCR from the poster
    3. EXTERNAL CONTEXT - LLM-synthesized content from scraped URLs
    4. ENTITIES - List of identified entities with their types
    5. NOTABLE CLUES - Important details found on the poster
    6. SPOTIFY - Enrichment data from Spotify API (added in Stage 2)
    7. GOOGLE_PLACES - Enrichment data from Google Places API (added in Stage 2)

Usage:
    from apps.enrichment.context.context_document import ContextDocumentBuilder

    builder = ContextDocumentBuilder()
    context_doc = builder.build(
        poster_text="...",
        vision_result={...},
        scraped_content="...",
        enriched_entities=[...]
    )

    # After enrichment, append external data:
    from apps.enrichment.context.context_document import (
        append_spotify_section,
        append_google_places_section,
    )
    context_doc = append_spotify_section(context_doc, "Artist Name", spotify_data)
    context_doc = append_google_places_section(context_doc, "Venue Name", places_data)

Performance Notes:
    - Building: < 10ms (string operations only)
    - Memory: ~5-20KB per document
    - No LLM calls (just formatting)
"""

import logging
from collections.abc import Callable
from typing import Any, Optional

from apps.shared.constants import (
    CONTENT_PREVIEW_LENGTH_100,
    CONTENT_PREVIEW_LENGTH_200,
    MIN_DESCRIPTION_LENGTH,
    MIN_SUBSTANTIAL_CONTENT_LENGTH,
)

logger = logging.getLogger(__name__)


class ContextDocumentBuilder:
    """
    Builds comprehensive Context Documents for posters.

    The Context Document is the single source of truth that combines:
    - Vision analysis (what we see)
    - Website scraping (external context)
    - OCR text (poster_text)
    - Extracted entities
    - Event details
    """

    def build(
        self,
        poster_text: str = "",
        vision_result: Optional[dict[str, Any]] = None,  # noqa: ARG002
        vision_context: Optional[dict[str, Any]] = None,
        events: Optional[list[dict[str, Any]]] = None,
        entities: Optional[list[dict[str, Any]]] = None,
        scraped_content: str = "",
        user_provided_urls: Optional[list[str]] = None,
        location_hint: Optional[str] = None,
        extra_context: Optional[str] = None,
        enriched_entities: Optional[list[dict[str, Any]]] = None,
        website_url: Optional[str] = None,
        event_page_content: str = "",
    ) -> str:
        """
        Build a comprehensive Context Document.

        @param poster_text: OCR text from the poster
        @type poster_text: str
        @param vision_result: Full vision analysis result
        @type vision_result: Optional[Dict[str, Any]]
        @param vision_context: Vision context (theme, atmosphere, etc.)
        @type vision_context: Optional[Dict[str, Any]]
        @param events: Extracted events from vision analysis
        @type events: Optional[List[Dict[str, Any]]]
        @param entities: Raw entities from vision analysis
        @type entities: Optional[List[Dict[str, Any]]]
        @param scraped_content: LLM-synthesized content from scraped URLs
        @type scraped_content: str
        @param user_provided_urls: List of URLs provided by the user
        @type user_provided_urls: Optional[List[str]]
        @param location_hint: User-provided location hint
        @type location_hint: Optional[str]
        @param extra_context: Additional user-provided context
        @type extra_context: Optional[str]
        @param enriched_entities: Entities after enrichment (Stage 3)
        @type enriched_entities: Optional[List[Dict[str, Any]]]
        @param website_url: Event-specific or venue website URL
        @type website_url: Optional[str]
        @param event_page_content: Content scraped from event-specific page
        @type event_page_content: str
        @return: Comprehensive Context Document
        @rtype: str
        """
        sections = []

        # Section 1: EVENT SUMMARY (including pricing, time, website)
        event_summary = self._build_event_summary(
            events=events or [], vision_context=vision_context or {}, website_url=website_url
        )
        if event_summary:
            sections.append(f"## EVENT SUMMARY\n{event_summary}")

        # Section 2: POSTER TEXT (OCR)
        if poster_text and poster_text.strip():
            sections.append(f"## POSTER TEXT\n{poster_text.strip()}")

        # Section 3: USER-PROVIDED CONTEXT
        user_context = self._build_user_context(
            user_provided_urls=user_provided_urls,
            location_hint=location_hint,
            extra_context=extra_context,
        )
        if user_context:
            sections.append(f"## USER-PROVIDED CONTEXT\n{user_context}")

        # Section 4: EXTERNAL CONTEXT (scraped websites)
        # Preserve EXTERNAL CONTEXT from original context doc if it exists
        if scraped_content and scraped_content.strip():
            content = scraped_content.strip()
            # Check if this is already a context doc (starts with ## section headers)
            if content.startswith("## "):
                # This is an existing context doc - extract just the raw external content
                external_content = self._extract_raw_content_from_context_doc(content)
                if external_content:
                    sections.append(f"## EXTERNAL CONTEXT (from websites)\n{external_content}")
                else:
                    # If extraction failed, try to preserve the whole EXTERNAL CONTEXT section
                    # This handles cases where the format might be slightly different
                    marker = "## EXTERNAL CONTEXT"
                    if marker in content:
                        # Extract the entire EXTERNAL CONTEXT section including header
                        start_idx = content.find(marker)
                        next_section = content.find("\n## ", start_idx + len(marker))
                        if next_section == -1:
                            external_section = content[start_idx:].strip()
                        else:
                            external_section = content[start_idx:next_section].strip()
                        if external_section:
                            sections.append(external_section)
            else:
                # Raw scraped content - use as-is
                sections.append(f"## EXTERNAL CONTEXT (from websites)\n{content}")

        # Section 4b: EVENT PAGE CONTENT (from event-specific URL)
        if event_page_content and event_page_content.strip():
            sections.append(f"## EVENT PAGE DETAILS\n{event_page_content.strip()}")

        # Section 5: ENTITIES
        entity_section = self._build_entity_section(
            entities=entities or [], enriched_entities=enriched_entities
        )
        if entity_section:
            sections.append(f"## ENTITIES\n{entity_section}")

        # Section 6: NOTABLE CLUES
        notable_clues = self._build_notable_clues(vision_context or {})
        if notable_clues:
            sections.append(f"## NOTABLE CLUES\n{notable_clues}")

        # Combine all sections
        context_doc = "\n\n".join(sections)

        logger.debug(
            f"Built Context Document: {len(context_doc)} characters, {len(sections)} sections"
        )

        return context_doc

    def _build_event_summary(
        self,
        events: list[dict[str, Any]],
        vision_context: dict[str, Any],
        website_url: Optional[str] = None,
    ) -> str:
        """
        Build event summary section.

        @param events: List of extracted events
        @type events: List[Dict[str, Any]]
        @param vision_context: Vision context
        @type vision_context: Dict[str, Any]
        @param website_url: Event website URL
        @type website_url: Optional[str]
        @return: Event summary text
        @rtype: str
        """
        parts = []

        # Event type and theme
        event_type = vision_context.get("event_type", "")
        overall_theme = vision_context.get("overall_theme", "")

        if overall_theme:
            parts.append(f"Theme: {overall_theme}")
        if event_type:
            parts.append(f"Event Type: {event_type}")

        # Atmosphere
        atmosphere_tags = vision_context.get("atmosphere_tags", [])
        if atmosphere_tags:
            parts.append(f"Atmosphere: {', '.join(atmosphere_tags)}")

        # Genre hints (for music events)
        genre_hints = vision_context.get("genre_hints", [])
        if genre_hints:
            parts.append(f"Genre: {', '.join(genre_hints)}")

        # Primary event details
        if events:
            event = events[0]
            title = event.get("title", "")
            if title:
                parts.append(f"Title: {title}")

            # Date/time
            event_datetime = event.get("event_datetime")
            schedule = event.get("schedule", [])
            if event_datetime:
                parts.append(f"Date/Time: {event_datetime}")
            if schedule:
                parts.append(f"Schedule: {', '.join(schedule)}")

            # Time info (doors, start time, etc.)
            time_info = event.get("time_info", [])
            if time_info:
                parts.append(f"Time Details: {', '.join(time_info)}")

            # Location
            location = event.get("location", "")
            if location:
                parts.append(f"Location: {location}")

            # Pricing
            pricing = event.get("pricing", {})
            if pricing and isinstance(pricing, dict):
                pricing_str = self._format_pricing(pricing)
                if pricing_str:
                    parts.append(f"Pricing: {pricing_str}")

            # Website URL
            if website_url:
                parts.append(f"Website: {website_url}")

            # Description (full, not truncated)
            description = event.get("description", "")
            if description and len(description) > MIN_DESCRIPTION_LENGTH:
                parts.append(f"Description: {description}")

        return "\n".join(parts)

    def _format_pricing(self, pricing: dict[str, Any]) -> str:
        """
        Format pricing dict into readable string.

        @param pricing: Pricing dictionary
        @type pricing: Dict[str, Any]
        @return: Formatted pricing string
        @rtype: str
        """
        if pricing.get("free"):
            return "Free"

        parts = []
        currency_code = pricing.get("currency", "EUR")

        # Normalize currency display
        currency_symbol = (
            "€"
            if currency_code and currency_code.upper() in ["EUR", "EURO"]
            else (currency_code or "")
        )

        min_price = pricing.get("min")
        max_price = pricing.get("max")
        amount = pricing.get("amount")

        # Always show the price range/amount first
        if min_price is not None and max_price is not None:
            parts.append(f"{currency_symbol}{min_price} - {currency_symbol}{max_price}")
        elif amount is not None:
            parts.append(f"{currency_symbol}{amount}")
        elif min_price is not None:
            parts.append(f"From {currency_symbol}{min_price}")
        elif max_price is not None:
            parts.append(f"Up to {currency_symbol}{max_price}")

        # Add details after the price range/amount
        details = pricing.get("details", "")
        if details and "not visible" not in details.lower():
            if parts:
                parts.append(f"({details})")
            else:
                parts.append(details)

        # Always return price range/amount even if no details
        return " ".join(parts) if parts else ""

    def _build_user_context(
        self,
        user_provided_urls: Optional[list[str]],
        location_hint: Optional[str],
        extra_context: Optional[str],
    ) -> str:
        """
        Build user-provided context section.

        @param user_provided_urls: List of URLs from user
        @param location_hint: Location hint from user
        @param extra_context: Extra context from user
        @return: User context text
        """
        parts = []

        if user_provided_urls:
            if len(user_provided_urls) == 1:
                parts.append(f"URL: {user_provided_urls[0]}")
            else:
                parts.append(f"URLs ({len(user_provided_urls)}):")
                for url in user_provided_urls:
                    parts.append(f"  - {url}")
        if location_hint:
            parts.append(f"Location hint: {location_hint}")
        if extra_context:
            parts.append(f"Additional context: {extra_context}")

        return "\n".join(parts)

    def _format_social_media_links(self, social_media: dict[str, Any]) -> str:
        """
        Format social media data into a display string.

        @param social_media: Social media dictionary with platform keys
        @return: Formatted social media string or empty string
        """
        if not social_media or not isinstance(social_media, dict):
            return ""

        sm_links = []
        for platform, data in social_media.items():
            if isinstance(data, dict) and data.get("url"):
                sm_links.append(f"{platform}: {data['url']}")
            elif isinstance(data, str) and data.startswith("http"):
                # Handle case where social_media is just URL string
                sm_links.append(f"{platform}: {data}")

        return f"\n  Social Media: {', '.join(sm_links)}" if sm_links else ""

    def _format_venue_data(self, google_places: dict[str, Any]) -> str:
        """
        Format Google Places venue data into display lines.

        @param google_places: Google Places data dictionary
        @return: Formatted venue data string or empty string
        """
        if not google_places or not isinstance(google_places, dict):
            return ""

        lines = []

        # Website
        website = google_places.get("website") or google_places.get("websiteUri")
        if website:
            lines.append(f"\n  Website: {website}")

        # Address
        address = google_places.get("address") or google_places.get("formattedAddress")
        if address:
            lines.append(f"\n  Address: {address}")

        # Phone
        phone = google_places.get("phone") or google_places.get("internationalPhoneNumber")
        if phone:
            lines.append(f"\n  Phone: {phone}")

        # Rating
        rating = google_places.get("rating")
        user_count = google_places.get("user_rating_count") or google_places.get("userRatingCount")
        if rating and user_count:
            lines.append(f"\n  Rating: {rating}/5 ({user_count} reviews)")

        return "".join(lines)

    def _format_spotify_data(self, spotify: dict[str, Any]) -> str:
        """
        Format Spotify data for musical performers.

        @param spotify: Spotify data dictionary
        @return: Formatted Spotify URL string or empty string
        """
        if not spotify or not isinstance(spotify, dict):
            return ""

        spotify_url = spotify.get("artist_url") or spotify.get("url")
        return f"\n  Spotify: {spotify_url}" if spotify_url else ""

    def _build_entity_section(
        self,
        entities: list[dict[str, Any]],
        enriched_entities: Optional[list[dict[str, Any]]] = None,
    ) -> str:
        """
        Build entities section.

        Uses enriched entities if available, otherwise raw entities.

        @param entities: Raw entities from vision
        @param enriched_entities: Enriched entities (if available)
        @return: Entity section text
        """
        # Prefer enriched entities if available
        entity_list = enriched_entities if enriched_entities else entities

        if not entity_list:
            return ""

        parts = []
        for entity in entity_list:
            name = entity.get("name", "Unknown")
            entity_type = entity.get("entity_type", "unknown")
            confidence = entity.get("confidence", 0)

            # Format: "- Name (type, confidence%)"
            line = f"- {name} ({entity_type}"
            if confidence > 0:
                line += f", {int(confidence * 100)}% confidence"
            line += ")"

            # Add brief description if available
            description = entity.get("description") or entity.get("biography", "")
            if description:
                max_description_chars = (
                    2_000  # Increased from 150 - descriptions are valuable context
                )
                brief = (
                    description[:max_description_chars] + "..."
                    if len(description) > max_description_chars
                    else description
                )
                line += f"\n  {brief}"

            # Add social media links
            line += self._format_social_media_links(entity.get("social_media", {}))

            # For venues: Add Google Places data
            entity_type_lower = entity_type.lower()
            if "venue" in entity_type_lower:
                line += self._format_venue_data(entity.get("google_places", {}))

            # For musical performers: Add Spotify URL
            if (
                "musical" in entity_type_lower
                or "performer" in entity_type_lower
                or "dj" in entity_type_lower
                or "band" in entity_type_lower
            ):
                line += self._format_spotify_data(entity.get("spotify", {}))

            parts.append(line)

        return "\n".join(parts)

    def _build_notable_clues(self, vision_context: dict[str, Any]) -> str:
        """
        Build notable clues section.

        @param vision_context: Vision context
        @return: Notable clues text
        """
        notable_clues = vision_context.get("notable_clues", [])

        if not notable_clues:
            return ""

        return "\n".join(f"- {clue}" for clue in notable_clues)

    def _extract_raw_content_from_context_doc(self, context_doc: str) -> str:
        """
        Extract raw external content from an existing context document.

        Looks for the EXTERNAL CONTEXT section and extracts just the raw
        scraped content (e.g., "FROM USER URL:..." or "FROM QR CODE:...").

        @param context_doc: Existing context document
        @type context_doc: str
        @return: Raw external content or empty string
        @rtype: str
        """
        # Look for EXTERNAL CONTEXT section
        marker = "## EXTERNAL CONTEXT"
        start_idx = context_doc.find(marker)

        if start_idx == -1:
            return ""

        # Find the content after the section header
        content_start = context_doc.find("\n", start_idx)
        if content_start == -1:
            return ""
        content_start += 1

        # Find the next section (## ...)
        next_section = context_doc.find("\n## ", content_start)
        if next_section == -1:
            raw_content = context_doc[content_start:].strip()
        else:
            raw_content = context_doc[content_start:next_section].strip()

        # Return the raw content if it looks like scraped content
        # Check for common patterns: "FROM USER URL", "FROM QR CODE", or content with URLs
        if (
            raw_content.startswith("FROM ")
            or "URL:" in raw_content[:CONTENT_PREVIEW_LENGTH_100]
            or "http" in raw_content[:CONTENT_PREVIEW_LENGTH_200]
            or len(raw_content) > MIN_SUBSTANTIAL_CONTENT_LENGTH
        ):  # If it's substantial content, likely scraped
            return raw_content

        return ""

    def update_with_enrichment(
        self,
        existing_context_doc: str,
        enriched_entities: list[dict[str, Any]],
        additional_scraped_content: str = "",
    ) -> str:
        """
        Update an existing Context Document with enrichment results.

        Called after Stage 3 enrichment to add enriched entity information
        and any additional scraped content (e.g., from event-specific pages).

        @param existing_context_doc: Current context document
        @param enriched_entities: Entities after enrichment
        @param additional_scraped_content: Additional scraped content
        @return: Updated context document
        """
        sections = existing_context_doc.split("\n\n## ")

        # Update or add ENTITIES section
        entity_section = self._build_entity_section([], enriched_entities)

        updated_sections = []
        entities_updated = False

        for section in sections:
            if section.startswith("ENTITIES\n") or section.startswith("## ENTITIES\n"):
                # Replace existing entities section
                updated_sections.append(f"ENTITIES\n{entity_section}")
                entities_updated = True
            else:
                updated_sections.append(section)

        if not entities_updated and entity_section:
            updated_sections.append(f"ENTITIES\n{entity_section}")

        # Add additional scraped content if provided
        if additional_scraped_content:
            updated_sections.append(
                f"ADDITIONAL CONTEXT (from event page)\n{additional_scraped_content}"
            )

        # Reconstruct document
        result = updated_sections[0]
        for section in updated_sections[1:]:
            if not section.startswith("## "):
                result += f"\n\n## {section}"
            else:
                result += f"\n\n{section}"

        return result


def build_context_document(
    poster_text: str = "",
    vision_result: Optional[dict[str, Any]] = None,
    vision_context: Optional[dict[str, Any]] = None,
    events: Optional[list[dict[str, Any]]] = None,
    entities: Optional[list[dict[str, Any]]] = None,
    scraped_content: str = "",
    user_provided_urls: Optional[list[str]] = None,
    location_hint: Optional[str] = None,
    extra_context: Optional[str] = None,
    enriched_entities: Optional[list[dict[str, Any]]] = None,
    website_url: Optional[str] = None,
    event_page_content: str = "",
) -> str:
    """
    Convenience function to build a Context Document.

    See ContextDocumentBuilder.build() for parameter documentation.
    """
    builder = ContextDocumentBuilder()
    return builder.build(
        poster_text=poster_text,
        vision_result=vision_result,
        vision_context=vision_context,
        events=events,
        entities=entities,
        scraped_content=scraped_content,
        user_provided_urls=user_provided_urls,
        location_hint=location_hint,
        extra_context=extra_context,
        enriched_entities=enriched_entities,
        website_url=website_url,
        event_page_content=event_page_content,
    )


# =============================================================================
# ENRICHMENT SECTION FORMATTERS
# =============================================================================
# These functions append external enrichment data to an existing context document.
# Called during Stage 2 (Entity Enrichment) after Spotify/Google Places lookups.
#
# To add a new enrichment type:
#   1. Create an appender function: append_<type>_section(context_doc, name, data) -> str
#   2. Register it: ENRICHMENT_APPENDERS["<type>"] = append_<type>_section
# =============================================================================

# Type alias for enrichment appender functions
EnrichmentAppender = Callable[[str, str, dict[str, Any]], str]

# Registry of enrichment type appenders - add new types here (OCP compliant)
ENRICHMENT_APPENDERS: dict[str, EnrichmentAppender] = {}


def append_spotify_section(
    context_doc: str,
    entity_name: str,
    spotify_data: dict[str, Any],
) -> str:
    """
    Append Spotify enrichment data as a structured section to context document.

    Creates a clearly marked section with artist URL, embed URL, genres,
    top tracks, and popularity metrics that the LLM compiler can use.

    @param context_doc: Existing context document to append to
    @type context_doc: str
    @param entity_name: Name of the artist/entity this data belongs to
    @type entity_name: str
    @param spotify_data: Spotify API response data from SpotifyExtractor
    @type spotify_data: Dict[str, Any]
    @return: Context document with Spotify section appended
    @rtype: str

    Example spotify_data structure (from SpotifyExtractor.get_artist_details):
        {
            "id": "abc123",
            "name": "Artist Name",
            "external_urls": {"spotify": "https://open.spotify.com/artist/..."},
            "embed_urls": {"spotify_embed": "https://open.spotify.com/embed/artist/..."},
            "genres": ["jazz", "soul"],
            "followers": {"total": 50000},
            "popularity": 65,
            "top_tracks": {"tracks": [{"name": "Track 1", ...}, ...]},
            "albums": {"items": [{"name": "Album 1", ...}, ...]}
        }
    """
    if not spotify_data:
        logger.debug(f"No Spotify data to append for entity: {entity_name}")
        return context_doc

    # Extract key fields with safe defaults
    # Support both Spotify API response structure (external_urls.spotify)
    # and enriched entity structure (direct url key)
    external_urls = spotify_data.get("external_urls", {})
    embed_urls = spotify_data.get("embed_urls", {})
    spotify_url = external_urls.get("spotify", "") or spotify_data.get("url", "")
    embed_url = embed_urls.get("spotify_embed", "") or spotify_data.get("embed_url", "")

    # If no embed URL but we have the main URL, construct it
    if not embed_url and spotify_url:
        embed_url = spotify_url.replace("open.spotify.com/", "open.spotify.com/embed/")

    genres = spotify_data.get("genres", [])
    followers = spotify_data.get("followers", {})
    if isinstance(followers, dict):
        follower_count = followers.get("total", 0)
    else:
        follower_count = followers if isinstance(followers, int) else 0

    popularity = spotify_data.get("popularity", 0)

    # Extract top tracks
    top_tracks_data = spotify_data.get("top_tracks", {})
    if isinstance(top_tracks_data, dict):
        tracks = top_tracks_data.get("tracks", [])
    elif isinstance(top_tracks_data, list):
        tracks = top_tracks_data
    else:
        tracks = []

    # Format top tracks (limit to 5)
    track_lines = []
    for track in tracks[:5]:
        track_name = track.get("name", "Unknown")
        track_popularity = track.get("popularity", 0)
        album_info = track.get("album", {})
        album_name = album_info.get("name", "") if isinstance(album_info, dict) else ""

        if album_name:
            track_lines.append(
                f"  - {track_name} (from *{album_name}*, popularity: {track_popularity})"
            )
        else:
            track_lines.append(f"  - {track_name} (popularity: {track_popularity})")

    tracks_text = "\n".join(track_lines) if track_lines else "  (no top tracks available)"

    # Build the section
    section_parts = [
        f"\n\n=== SPOTIFY: {entity_name} ===",
    ]

    if spotify_url:
        section_parts.append(f"Artist URL: {spotify_url}")
    if embed_url:
        section_parts.append(f"Embed URL: {embed_url}")
    if genres:
        section_parts.append(f"Genres: {', '.join(genres)}")

    section_parts.append(f"Top Tracks:\n{tracks_text}")

    if follower_count > 0:
        section_parts.append(f"Followers: {follower_count:,}")
    if popularity > 0:
        section_parts.append(f"Popularity: {popularity}/100")

    section = "\n".join(section_parts)

    logger.debug(f"Appended Spotify section for {entity_name}: {len(section)} chars")
    return context_doc + section


# Register Spotify appender in the enrichment registry
ENRICHMENT_APPENDERS["spotify"] = append_spotify_section


def append_google_places_section(
    context_doc: str,
    venue_name: str,
    places_data: dict[str, Any],
) -> str:
    """
    Append Google Places enrichment data as a structured section to context document.

    Creates a clearly marked section with venue address, website, phone,
    rating, and Google Maps link that the LLM compiler can use.

    @param context_doc: Existing context document to append to
    @type context_doc: str
    @param venue_name: Name of the venue this data belongs to
    @type venue_name: str
    @param places_data: Google Places API response data from GooglePlacesExtractor
    @type places_data: Dict[str, Any]
    @return: Context document with Google Places section appended
    @rtype: str

    Example places_data structure (from GooglePlacesExtractor.search_places):
        {
            "id": "ChIJ...",
            "name": "Venue Name",
            "address": "123 Main St, City, Country",
            "website": "https://venue.com",
            "phone_international": "+31 20 123 4567",
            "rating": 4.5,
            "user_rating_count": 250,
            "google_maps_uri": "https://maps.google.com/?cid=...",
            "editorial_summary": "A popular music venue...",
            "types": ["night_club", "bar", "establishment"]
        }
    """
    if not places_data:
        logger.debug(f"No Google Places data to append for venue: {venue_name}")
        return context_doc

    # Extract key fields with safe defaults
    address = places_data.get("address", "") or places_data.get("formattedAddress", "")
    website = places_data.get("website", "") or places_data.get("websiteUri", "")
    phone = places_data.get("phone_international", "") or places_data.get(
        "internationalPhoneNumber", ""
    )
    rating = places_data.get("rating", 0)
    review_count = places_data.get("user_rating_count", 0) or places_data.get("userRatingCount", 0)
    google_maps_uri = places_data.get("google_maps_uri", "") or places_data.get("googleMapsUri", "")
    editorial_summary = places_data.get("editorial_summary", "")
    venue_types = places_data.get("types", [])

    # Build the section
    section_parts = [
        f"\n\n=== GOOGLE_PLACES: {venue_name} ===",
    ]

    if address:
        section_parts.append(f"Address: {address}")
    if website:
        section_parts.append(f"Website: {website}")
    if phone:
        section_parts.append(f"Phone: {phone}")
    if rating > 0:
        if review_count > 0:
            section_parts.append(f"Rating: {rating}/5 ({review_count} reviews)")
        else:
            section_parts.append(f"Rating: {rating}/5")
    if google_maps_uri:
        section_parts.append(f"Google Maps: {google_maps_uri}")
    if editorial_summary:
        section_parts.append(f"Description: {editorial_summary}")
    if venue_types:
        # Format types nicely (replace underscores, title case)
        formatted_types = [t.replace("_", " ").title() for t in venue_types[:5]]
        section_parts.append(f"Type: {', '.join(formatted_types)}")

    section = "\n".join(section_parts)

    logger.debug(f"Appended Google Places section for {venue_name}: {len(section)} chars")
    return context_doc + section


# Register Google Places appender in the enrichment registry
ENRICHMENT_APPENDERS["google_places"] = append_google_places_section


def append_enrichment_sections(
    context_doc: str,
    enrichments: list[dict[str, Any]],
) -> str:
    """
    Append multiple enrichment sections to a context document.

    Convenience function for batch appending enrichment data from various sources.

    @param context_doc: Existing context document to append to
    @type context_doc: str
    @param enrichments: List of enrichment dictionaries with 'type', 'name', and 'data'
    @type enrichments: List[Dict[str, Any]]
    @return: Context document with all enrichment sections appended
    @rtype: str

    Example enrichments:
        [
            {"type": "spotify", "name": "Artist Name", "data": {...}},
            {"type": "google_places", "name": "Venue Name", "data": {...}},
        ]
    """
    for enrichment in enrichments:
        enrichment_type = enrichment.get("type", "").lower()
        entity_name = enrichment.get("name", "Unknown")
        data = enrichment.get("data", {})

        # Use registry lookup for OCP compliance - new types can be added
        # by registering in ENRICHMENT_APPENDERS without modifying this function
        appender = ENRICHMENT_APPENDERS.get(enrichment_type)
        if appender:
            context_doc = appender(context_doc, entity_name, data)
        else:
            logger.warning(f"Unknown enrichment type: {enrichment_type} for {entity_name}")

    return context_doc
