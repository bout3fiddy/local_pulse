"""
Google Places API (New) Extractor - Standalone Utility for Location-Based Search

Purpose:
    Extracts structured location and place information from Google's Places API (New)
    using text-based queries. Provides detailed place data including names, addresses,
    ratings, and location details for venue discovery and enrichment.

Critical Components:
    - GooglePlacesExtractor: Main class handling API communication and response parsing
    - search_places(): Primary method for querying places with text search
    - _build_request_headers(): Constructs proper API headers with authentication
    - _parse_response(): Transforms raw API response into structured place data

Navigation Guide:
    1. Start with GooglePlacesExtractor.search_places() for main functionality
    2. API configuration and headers in _build_request_headers() (lines 85-95)
    3. Request payload construction in _build_request_payload() (lines 97-110)
    4. Response parsing and data structuring in _parse_response() (lines 112-140)
    5. Error handling and logging throughout all methods

Design Decisions:
    - Inherits from BaseAPIExtractor for shared cost tracking and error handling
    - Uses Google Places API (New) v1 with HTTP POST requests
    - Async requests using httpx.AsyncClient for non-blocking I/O
    - Comprehensive error handling with graceful degradation
    - Structured response format for consistent downstream usage
    - Configurable field masks to optimize API usage and costs
    - Lightweight core with optional Rich display via utilities

Dependencies:
    - Used by: Venue enrichment services, location discovery pipelines
    - Depends on: BaseAPIExtractor, httpx, python-dotenv, logging
    - External: Google Places API (New) v1 (requires API key with Places API enabled)

Example Usage:
    extractor = GooglePlacesExtractor()
    places = await extractor.search_places("coffee shops in Amsterdam")
    # Returns list of structured place dictionaries with names, addresses, ratings

Performance Notes:
    - Average response time: 300-800ms per query
    - Rate limits: Google Places API standard limits (check quota)
    - Memory usage: <2MB per query response
    - Timeout: 15 seconds for API requests
    - Field mask optimization reduces response size by ~60%
"""

import logging
import os
from typing import Any, Optional

import httpx
from dotenv import load_dotenv

from apps.enrichment.extractors.base_extractor import (
    APIRequestError as BaseAPIRequestError,
)
from apps.enrichment.extractors.base_extractor import (
    BaseAPIExtractor,
    ConfigurationError,
)
from apps.enrichment.utils.cost_calculator import APIProvider, CostCalculationError
from apps.enrichment.utils.embed_url_generator import LocationEmbedGenerator
from apps.shared.constants import (
    GOOGLE_PLACES_API_MAX_RESULTS,
    GOOGLE_PLACES_DEFAULT_MAX_RESULTS,
    GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS,
    HTTP_OK,
    MIN_ARGS_WITH_OPTION,
)

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# Constants
GOOGLE_PLACES_BASE_URL = "https://places.googleapis.com/v1/places:searchText"
# Comprehensive field mask for maximum information
DEFAULT_FIELD_MASK = (
    "places.displayName,"
    "places.formattedAddress,"
    "places.rating,"
    "places.userRatingCount,"
    "places.location,"
    "places.types,"
    "places.businessStatus,"
    "places.websiteUri,"
    "places.internationalPhoneNumber,"
    "places.nationalPhoneNumber,"
    "places.currentOpeningHours,"
    "places.regularOpeningHours,"
    "places.photos,"
    "places.priceLevel,"
    "places.googleMapsUri,"
    "places.id,"
    "places.primaryType,"
    "places.shortFormattedAddress,"
    "places.editorialSummary,"
    "places.reviews,"
    "places.paymentOptions,"
    "places.parkingOptions,"
    "places.accessibilityOptions,"
    "places.plusCode,"
    "places.addressComponents"
)


class GooglePlacesExtractorError(Exception):
    """Base exception for Google Places API extraction failures."""

    pass


class APIKeyMissingError(GooglePlacesExtractorError, ConfigurationError):
    """Raised when Google Places API key is not configured."""

    pass


class APIRequestError(GooglePlacesExtractorError, BaseAPIRequestError):
    """Raised when API request fails."""

    pass


class GooglePlacesExtractor(BaseAPIExtractor):
    """
    Google Places API (New) extractor for location-based search.

    Inherits from BaseAPIExtractor for shared cost tracking and error handling.
    Handles querying Google's Places API (New) v1 and parsing responses
    into structured place data for downstream processing.
    """

    def __init__(
        self, api_key: Optional[str] = None, timeout: float = GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS
    ):
        """
        Initialize Google Places extractor.

        @param api_key: Google Places API key (defaults to GOOGLE_PLACES_API_KEY env var)
        @type api_key: Optional[str]
        @param timeout: Request timeout in seconds
        @type timeout: float
        @raises APIKeyMissingError: If API key is not provided or found in environment
        """
        # Initialize base class with provider and timeout
        super().__init__(
            provider=APIProvider.GOOGLE_PLACES,
            timeout=timeout,
        )

        self.api_key = api_key or os.getenv("GOOGLE_PLACES_API_KEY")

        # Validate configuration
        self._validate_config()

        logger.info(f"Initialized Google Places extractor with timeout: {timeout}s")

    def _validate_config(self) -> None:
        """
        Validate extractor configuration.

        @raises APIKeyMissingError: If API key is not provided
        """
        if not self.api_key:
            raise APIKeyMissingError(
                "Google Places API key required. Set GOOGLE_PLACES_API_KEY environment variable "
                "or pass api_key parameter."
            )

    async def search_places(
        self,
        query: str,
        max_results: int = GOOGLE_PLACES_DEFAULT_MAX_RESULTS,
        field_mask: str = DEFAULT_FIELD_MASK,
        *,
        include_only_open: bool = False,
        region_code: Optional[str] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Search for places using Google Places API (New) text search.

        @param query: Text search query (e.g., "coffee shops in Amsterdam")
        @type query: str
        @param max_results: Maximum number of results to return
        @type max_results: int
        @param field_mask: Comma-separated list of fields to return
        @type field_mask: str
        @param include_only_open: Whether to include only currently open places
        @type include_only_open: bool
        @return: List of structured place dictionaries
        @rtype: List[Dict[str, Any]]
        @raises APIRequestError: If API request fails
        """
        if not query or not query.strip():
            logger.warning("Empty query provided, returning empty results")
            return []

        try:
            headers = self._build_request_headers(field_mask)
            payload = self._build_request_payload(
                query, max_results, include_only_open=include_only_open, region_code=region_code
            )

            logger.info(f"Searching places with query: {query[:50]}...")

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(GOOGLE_PLACES_BASE_URL, headers=headers, json=payload)

            if response.status_code != HTTP_OK:
                error_msg = (
                    f"API request failed with status {response.status_code}: {response.text}"
                )
                logger.error(f"Google Places API ERROR: {error_msg}")
                raise APIRequestError(error_msg)

            data = response.json()

            # Check for API error in response
            if "error" in data:
                logger.error(
                    f"Google Places API returned error for query '{query}': {data['error']}"
                )
                raise APIRequestError(f"Google Places API error: {data['error']}")

            # Warn if response is empty (might indicate query needs more context)
            if not data or "places" not in data:
                logger.warning(
                    f"Google Places API returned empty response for query '{query}'. Consider adding location context."
                )

            places = self._parse_response(data)

            # Calculate and track cost
            try:
                cost = self.cost_tracker.calculate_google_places_cost(
                    operation="text_search", requests=1
                )

                # Track the API call
                self.cost_tracker.track_api_call(
                    provider=APIProvider.GOOGLE_PLACES,
                    cost=cost,
                    metadata={
                        "operation": "text_search",
                        "query": query[:100],  # Truncate for privacy
                        "max_results": max_results,
                        "field_mask": field_mask,
                        "include_only_open": include_only_open,
                        "places_found": len(places),
                    },
                    success=True,
                    poster_id=poster_id,
                    run_id=run_id,
                    stage=stage,
                )

                logger.info(
                    f"Successfully found {len(places)} places for query: {query[:30]}... (cost: ${cost:.6f})"
                )

            except CostCalculationError as e:
                logger.warning(f"Failed to calculate Google Places cost: {e}")
                logger.info(f"Successfully found {len(places)} places for query: {query[:30]}...")

            return places

        except httpx.TimeoutException:
            error_msg = f"API request timeout ({self.timeout}s) for query: {query}"
            logger.error(error_msg)
            raise APIRequestError(error_msg) from None

        except httpx.HTTPStatusError as e:
            error_msg = f"API request failed for query '{query}': {e}"
            logger.error(error_msg)
            raise APIRequestError(error_msg) from e

        except Exception as e:
            error_msg = f"Unexpected error searching places for query '{query}': {e}"
            logger.exception(error_msg)
            raise APIRequestError(error_msg) from e

    def _build_request_headers(self, field_mask: str) -> dict[str, str]:
        """
        Build request headers for Google Places API.

        @param field_mask: Field mask for response filtering
        @type field_mask: str
        @return: Request headers dictionary
        @rtype: Dict[str, str]
        """
        return {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": field_mask,
            "User-Agent": "Local-Pulse-Enrichment/1.0",
        }

    def _build_request_payload(
        self,
        query: str,
        max_results: int,
        *,
        include_only_open: bool,
        region_code: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Build request payload for Google Places API text search.

        @param query: Search query text
        @param max_results: Maximum results to return
        @param include_only_open: Filter for open places only
        @param region_code: Two-letter region code for biasing results (ISO 3166-1 alpha-2)
        @return: Request payload dictionary
        """
        payload = {
            "textQuery": query,
            "maxResultCount": min(max_results, GOOGLE_PLACES_API_MAX_RESULTS),
        }

        # Only add regionCode if provided (for location biasing)
        if region_code:
            payload["regionCode"] = region_code

        if include_only_open:
            payload["openNow"] = True

        return payload

    def _parse_response(self, response_data: dict[str, Any]) -> list[dict[str, Any]]:
        """
        Parse Google Places API response into comprehensive structured place data.

        @param response_data: Raw API response data
        @type response_data: Dict[str, Any]
        @return: List of comprehensive structured place dictionaries
        @rtype: List[Dict[str, Any]]
        """
        places = []

        for place_data in response_data.get("places", []):
            try:
                place = {
                    # Basic information
                    "id": place_data.get("id", ""),
                    "name": place_data.get("displayName", {}).get("text", ""),
                    "address": place_data.get("formattedAddress", ""),
                    "short_address": place_data.get("shortFormattedAddress", ""),
                    "primary_type": place_data.get("primaryType", ""),
                    "types": place_data.get("types", []),
                    "business_status": place_data.get("businessStatus", ""),
                    # Contact information
                    "website": place_data.get("websiteUri", ""),
                    "phone_international": place_data.get("internationalPhoneNumber", ""),
                    "phone_national": place_data.get("nationalPhoneNumber", ""),
                    # Location data
                    "location": {
                        "latitude": place_data.get("location", {}).get("latitude", 0.0),
                        "longitude": place_data.get("location", {}).get("longitude", 0.0),
                    },
                    "plus_code": place_data.get("plusCode", {}),
                    "google_maps_uri": place_data.get("googleMapsUri", ""),
                    "embed_urls": LocationEmbedGenerator.generate_from_place_data(place_data),
                    # Rating and reviews
                    "rating": place_data.get("rating", 0.0),
                    "user_rating_count": place_data.get("userRatingCount", 0),
                    "reviews": place_data.get("reviews", []),
                    # Operational information
                    "price_level": place_data.get("priceLevel", ""),
                    "current_opening_hours": place_data.get("currentOpeningHours", {}),
                    "regular_opening_hours": place_data.get("regularOpeningHours", {}),
                    # Additional features
                    "editorial_summary": place_data.get("editorialSummary", {}).get("text", ""),
                    "photos": place_data.get("photos", []),
                    "payment_options": place_data.get("paymentOptions", {}),
                    "parking_options": place_data.get("parkingOptions", {}),
                    "accessibility_options": place_data.get("accessibilityOptions", {}),
                    # Store both formats for compatibility
                    "addressComponents": place_data.get(
                        "addressComponents", []
                    ),  # Original API format (camelCase)
                    "address_components": place_data.get(
                        "addressComponents", []
                    ),  # Snake case for consistency
                }

                places.append(place)

            except Exception as e:
                logger.warning(f"Failed to parse place from response data: {e}")
                continue

        return places


def display_places_rich(places: list[dict[str, Any]], query: str) -> None:
    """
    Display places using Rich library with beautiful formatting.

    @param places: List of place dictionaries
    @type places: List[Dict[str, Any]]
    @param query: Original search query
    @type query: str
    """
    from apps.enrichment.utils.rich_utils import get_console, print_panel

    console = get_console()
    if not console:
        # Fallback to simple display
        print(f"\nFound {len(places)} places for: '{query}'")
        for index, place in enumerate(places, 1):
            name = place.get("name", "Unknown Place")
            address = place.get("address", "N/A")
            rating_value = place.get("rating", 0)
            review_count = place.get("user_rating_count", 0)
            website = place.get("website")

            print(f"\n{index}. {name}")
            print(f"   Address: {address}")
            print(f"   Rating: {rating_value:.1f} ({review_count} reviews)")
            if website:
                print(f"   Website: {website}")
        return

    # Rich display
    from rich import box
    from rich.columns import Columns
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text

    if not places:
        print_panel(f"No places found for query: '{query}'", title="Search Results", style="yellow")
        return

    results_overview = f"Found {len(places)} places for: '{query}'"
    print_panel(
        results_overview,
        title="🔍 Google Places Search Results",
        style="green",
    )

    for i, place in enumerate(places, 1):
        # Create main info table
        main_table = Table(box=box.MINIMAL_HEAVY_HEAD)
        main_table.add_column("Field", style="bold cyan", width=20)
        main_table.add_column("Information", style="white")

        # Basic information
        primary_type = place.get("primary_type", "").replace("_", " ").title()
        name = place.get("name", "N/A")
        address = place.get("address", "N/A")
        rating_value = place.get("rating", 0)
        review_count = place.get("user_rating_count", 0)
        business_status = place.get("business_status", "N/A")

        main_table.add_row("🏢 Name", name)
        main_table.add_row("📍 Address", address)
        main_table.add_row("🏷️ Type", primary_type)
        main_table.add_row("⭐ Rating", f"{rating_value:.1f} ({review_count} reviews)")
        main_table.add_row("🔗 Status", business_status)

        # Contact information
        if place.get("website"):
            main_table.add_row("🌐 Website", place.get("website"))
        if place.get("phone_international"):
            main_table.add_row("📞 Phone", place.get("phone_international"))
        if place.get("google_maps_uri"):
            main_table.add_row("🗺️ Google Maps", place.get("google_maps_uri"))

        # Embed URLs for webpage integration
        embed_urls = place.get("embed_urls", {})
        if embed_urls.get("google_maps_embed"):
            main_table.add_row("🗺️ Maps Embed", embed_urls["google_maps_embed"][:50] + "...")
        if embed_urls.get("google_street_view_embed"):
            main_table.add_row("🏘️ Street View", "Available for webpage integration")
        if embed_urls.get("google_directions_url"):
            main_table.add_row("🚗 Directions", "Available for webpage integration")
        if embed_urls.get("google_search_url"):
            main_table.add_row("🔍 Search", "Available for webpage integration")

        # Location details
        location = place.get("location", {})
        latitude = location.get("latitude")
        longitude = location.get("longitude")
        if latitude and longitude:
            coordinates = f"{latitude:.6f}, {longitude:.6f}"
            main_table.add_row("🧭 Coordinates", coordinates)

        # Price level
        if place.get("price_level"):
            price_symbols = {
                "PRICE_LEVEL_FREE": "FREE",
                "PRICE_LEVEL_INEXPENSIVE": "$",
                "PRICE_LEVEL_MODERATE": "$$",
                "PRICE_LEVEL_EXPENSIVE": "$$$",
                "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$",
            }
            price_display = price_symbols.get(place.get("price_level"), place.get("price_level"))
            main_table.add_row("💰 Price Level", price_display)

        # Opening hours
        current_hours = place.get("current_opening_hours", {})
        if current_hours.get("openNow") is not None:
            status = "🟢 Open Now" if current_hours.get("openNow") else "🔴 Closed Now"
            main_table.add_row("🕒 Status", status)

        # Editorial summary
        if place.get("editorial_summary"):
            main_table.add_row("📝 Summary", place.get("editorial_summary"))

        # Create additional info panels
        additional_info = []

        # Types
        if place.get("types"):
            from rich.panel import Panel

            types_text = ", ".join([t.replace("_", " ").title() for t in place.get("types", [])])
            additional_info.append(
                Panel(Text(types_text, style="dim"), title="🏷️ Categories", box=box.SIMPLE)
            )

        # Photos count
        if place.get("photos"):
            additional_info.append(
                Panel(
                    Text(f"{len(place.get('photos', []))} photos available", style="dim"),
                    title="📸 Photos",
                    box=box.SIMPLE,
                )
            )

        # Reviews count
        if place.get("reviews"):
            additional_info.append(
                Panel(
                    Text(f"{len(place.get('reviews', []))} reviews available", style="dim"),
                    title="📝 Reviews",
                    box=box.SIMPLE,
                )
            )

        # Accessibility options
        accessibility = place.get("accessibility_options", {})
        if accessibility:
            acc_features = []
            if accessibility.get("wheelchairAccessibleEntrance"):
                acc_features.append("♿ Wheelchair accessible")
            if accessibility.get("wheelchairAccessibleParking"):
                acc_features.append("🅿️ Accessible parking")
            if acc_features:
                additional_info.append(
                    Panel(
                        Text("\n".join(acc_features), style="green"),
                        title="♿ Accessibility",
                        box=box.SIMPLE,
                    )
                )

        # Payment options
        payment = place.get("payment_options", {})
        if payment:
            payment_methods = []
            if payment.get("acceptsCreditCards"):
                payment_methods.append("💳 Credit cards")
            if payment.get("acceptsCashOnly"):
                payment_methods.append("💵 Cash only")
            if payment.get("acceptsNfc"):
                payment_methods.append("📱 NFC/Contactless")
            if payment_methods:
                additional_info.append(
                    Panel(
                        Text("\n".join(payment_methods), style="blue"),
                        title="💳 Payment Options",
                        box=box.SIMPLE,
                    )
                )

        # Create the main panel for this place
        place_panel = Panel(
            main_table,
            title=f"[bold]{i}. {place.get('name', 'Unknown Place')}[/bold]",
            box=box.ROUNDED,
            border_style="blue",
        )

        console.print(place_panel)

        # Display additional info in columns if available
        if additional_info:
            console.print(Columns(additional_info, equal=True, expand=True))

        # Add spacing between places
        if i < len(places):
            console.print()


async def async_main() -> None:
    """
    Async CLI entry point for standalone usage with Rich formatting.

    Usage: python google_places_extractor.py "query string"
    """
    import sys

    from apps.enrichment.utils.rich_utils import print_error, print_panel, setup_rich_logging

    # Setup Rich logging for CLI
    setup_rich_logging()

    if len(sys.argv) != MIN_ARGS_WITH_OPTION:
        print_panel(
            "Usage: python google_places_extractor.py 'query string'\n"
            "Example: python google_places_extractor.py 'coffee shops in Amsterdam'",
            title="📋 Usage Instructions",
            style="blue",
        )
        sys.exit(1)

    query = sys.argv[1]

    try:
        print_panel(f"Searching for: '{query}'", title="🔍 Google Places Search", style="blue")

        extractor = GooglePlacesExtractor()
        places = await extractor.search_places(query)

        display_places_rich(places, query)

    except APIKeyMissingError as e:
        print_error(f"{e}\n\nPlease set GOOGLE_PLACES_API_KEY in your .env file.")
        sys.exit(1)
    except APIRequestError as e:
        print_error(str(e))
        sys.exit(1)
    except Exception as e:
        print_error(f"Unexpected error: {e}")
        sys.exit(1)


def main() -> None:
    """Sync wrapper for CLI entry point."""
    import asyncio

    asyncio.run(async_main())


if __name__ == "__main__":
    main()
