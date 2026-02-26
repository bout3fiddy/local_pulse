"""
Tests for Embed URL Generator Utilities

Test Coverage:
    - SpotifyEmbedGenerator: URL generation for artists, tracks, albums
    - LocationEmbedGenerator: URL generation for Google Maps/Places
    - ID extraction from web URLs
    - Edge cases and error handling

Design Principles:
    - Tests business logic, not implementation details (DRY)
    - Uses fixtures for reusable test data (DRY)
    - Single responsibility per test method (SRP)
    - Tests behavior, not internal state
"""

import pytest

from local_pulse.pipeline.enrichment.utils.embed_url_generator import (
    SPOTIFY_URL_TOKENS,
    LocationEmbedGenerator,
    SpotifyEmbedGenerator,
)
from local_pulse.shared.url_validator import (
    extract_id_from_url_prefix,
    extract_spotify_id_and_type_from_url,
    extract_url_domain,
    extract_url_path_segments,
)

# =============================================================================
# Test Constants
# =============================================================================

VALID_ARTIST_ID = "0OdUWJ0sBjDrqHygGUXeCF"
VALID_TRACK_ID = "6rqhFgbbKwnb9MLmUQDhG6"
VALID_ALBUM_ID = "7dK54iZuOxXFarGhXwEXfF"

SPOTIFY_WEB_BASE = "https://open.spotify.com"
SPOTIFY_EMBED_BASE = "https://open.spotify.com/embed"

GOOGLE_MAPS_BASE = "https://maps.google.com/maps"

EXAMPLE_DOMAIN_URL = "https://www.example.com/path"
EXAMPLE_NO_SCHEME_URL = "example.com/path"
EXAMPLE_PATH_URL = "https://example.com/a/b?x=1"
EXAMPLE_ROOT_URL = "https://example.com"

TEST_LATITUDE = 37.7749
TEST_LONGITUDE = -122.4194
TEST_PLACE_ID = "ChIJN1t_tDeuEmsRUsoyG83frY4"
TEST_PLACE_NAME = "Blue Bottle Coffee"
TEST_ADDRESS = "1 Ferry Building, San Francisco"


# =============================================================================
# SpotifyEmbedGenerator Tests
# =============================================================================


class TestSpotifyEmbedGenerator:
    """Tests for SpotifyEmbedGenerator static methods."""

    # -------------------------------------------------------------------------
    # Artist Embed URL Tests
    # -------------------------------------------------------------------------

    def test_generate_artist_embed_urls_with_id(self):
        """Verify artist embed URLs are generated correctly with ID."""
        result = SpotifyEmbedGenerator.generate(VALID_ARTIST_ID, "artist")

        assert result["spotify_web"] == f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"
        assert result["spotify_uri"] == f"spotify:artist:{VALID_ARTIST_ID}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/artist/{VALID_ARTIST_ID}"
        assert "spotify_embed_radio" in result
        assert "theme=0" in result["spotify_embed_radio"]

    def test_generate_artist_embed_urls_preserves_web_url(self):
        """When web_url is provided, it should be preserved in output."""
        custom_url = f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}?si=abc123"
        result = SpotifyEmbedGenerator.generate(VALID_ARTIST_ID, "artist", custom_url)

        assert result["spotify_web"] == custom_url

    # -------------------------------------------------------------------------
    # Track Embed URL Tests
    # -------------------------------------------------------------------------

    def test_generate_track_embed_urls_with_id(self):
        """Verify track embed URLs are generated correctly with ID."""
        result = SpotifyEmbedGenerator.generate(VALID_TRACK_ID, "track")

        assert result["spotify_web"] == f"{SPOTIFY_WEB_BASE}/track/{VALID_TRACK_ID}"
        assert result["spotify_uri"] == f"spotify:track:{VALID_TRACK_ID}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/track/{VALID_TRACK_ID}"
        assert "spotify_embed_compact" in result
        assert "size=compact" in result["spotify_embed_compact"]

    # -------------------------------------------------------------------------
    # Album Embed URL Tests
    # -------------------------------------------------------------------------

    def test_generate_album_embed_urls_with_id(self):
        """Verify album embed URLs are generated correctly with ID."""
        result = SpotifyEmbedGenerator.generate(VALID_ALBUM_ID, "album")

        assert result["spotify_web"] == f"{SPOTIFY_WEB_BASE}/album/{VALID_ALBUM_ID}"
        assert result["spotify_uri"] == f"spotify:album:{VALID_ALBUM_ID}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/album/{VALID_ALBUM_ID}"
        assert "spotify_embed_compact" in result

    # -------------------------------------------------------------------------
    # ID Extraction from URL Tests
    # -------------------------------------------------------------------------

    def test_extract_artist_id_from_url(self):
        """Extract artist ID from web URL when spotify_id is empty."""
        web_url = f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"
        result = SpotifyEmbedGenerator.generate("", "artist", web_url)

        assert result["spotify_uri"] == f"spotify:artist:{VALID_ARTIST_ID}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/artist/{VALID_ARTIST_ID}"

    def test_extract_track_id_from_url(self):
        """Extract track ID from web URL when spotify_id is empty."""
        web_url = f"{SPOTIFY_WEB_BASE}/track/{VALID_TRACK_ID}?context=album"
        result = SpotifyEmbedGenerator.generate("", "track", web_url)

        assert result["spotify_uri"] == f"spotify:track:{VALID_TRACK_ID}"

    def test_extract_album_id_from_url(self):
        """Extract album ID from web URL when spotify_id is empty."""
        web_url = f"{SPOTIFY_WEB_BASE}/album/{VALID_ALBUM_ID}"
        result = SpotifyEmbedGenerator.generate("", "album", web_url)

        assert result["spotify_uri"] == f"spotify:album:{VALID_ALBUM_ID}"

    def test_url_with_query_params_extracts_id_correctly(self):
        """Verify ID extraction works when URL has query parameters."""
        web_url = f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}?si=abc123&utm_source=copy"
        result = SpotifyEmbedGenerator.generate("", "artist", web_url)

        # ID should be extracted without query params
        assert result["spotify_uri"] == f"spotify:artist:{VALID_ARTIST_ID}"

    # -------------------------------------------------------------------------
    # Edge Cases and Error Handling
    # -------------------------------------------------------------------------

    def test_returns_empty_for_missing_inputs(self):
        """Return empty dict when both spotify_id and web_url are missing."""
        result = SpotifyEmbedGenerator.generate("", "artist", "")
        assert result == {}

    def test_returns_empty_for_invalid_url(self):
        """Return empty dict when web_url doesn't contain extractable ID."""
        result = SpotifyEmbedGenerator.generate("", "artist", "https://example.com")
        assert result == {}

    def test_returns_empty_for_unrecognized_spotify_path(self):
        """Return empty dict when Spotify URL contains unsupported entity type."""
        web_url = f"{SPOTIFY_WEB_BASE}/playlist/12345"
        result = SpotifyEmbedGenerator.generate("", "artist", web_url)
        assert result == {}

    def test_id_takes_precedence_over_url_for_embed(self):
        """When both spotify_id and web_url are provided, ID takes precedence for embed."""
        different_id = "differentId12345"
        web_url = f"{SPOTIFY_WEB_BASE}/artist/{VALID_ARTIST_ID}"

        result = SpotifyEmbedGenerator.generate(different_id, "artist", web_url)

        # Embed should use the provided ID
        assert result["spotify_uri"] == f"spotify:artist:{different_id}"
        assert result["spotify_embed"] == f"{SPOTIFY_EMBED_BASE}/artist/{different_id}"
        # But web URL should be preserved as provided
        assert result["spotify_web"] == web_url


# =============================================================================
# LocationEmbedGenerator Tests
# =============================================================================


class TestLocationEmbedGenerator:
    """Tests for LocationEmbedGenerator static methods."""

    # -------------------------------------------------------------------------
    # Coordinate-based Embed Tests
    # -------------------------------------------------------------------------

    def test_generate_coordinate_embeds(self):
        """Verify coordinate-based embed URLs are generated correctly."""
        result = LocationEmbedGenerator.generate(
            latitude=TEST_LATITUDE,
            longitude=TEST_LONGITUDE,
        )

        assert "google_maps_embed" in result
        assert f"q={TEST_LATITUDE},{TEST_LONGITUDE}" in result["google_maps_embed"]
        assert "output=embed" in result["google_maps_embed"]

        assert "google_maps_static_embed" in result
        assert f"center={TEST_LATITUDE},{TEST_LONGITUDE}" in result["google_maps_static_embed"]

        assert "google_street_view_embed" in result
        assert f"cbll={TEST_LATITUDE},{TEST_LONGITUDE}" in result["google_street_view_embed"]

    # -------------------------------------------------------------------------
    # Place ID-based Embed Tests
    # -------------------------------------------------------------------------

    def test_generate_place_id_embeds(self):
        """Verify place ID-based embed URLs are generated correctly."""
        result = LocationEmbedGenerator.generate(place_id=TEST_PLACE_ID)

        assert "google_places_embed" in result
        assert f"cid={TEST_PLACE_ID}" in result["google_places_embed"]

    # -------------------------------------------------------------------------
    # Navigation/Search URL Tests
    # -------------------------------------------------------------------------

    def test_generate_navigation_embeds_with_name_and_address(self):
        """Verify navigation URLs are generated with name and address."""
        result = LocationEmbedGenerator.generate(
            place_name=TEST_PLACE_NAME,
            address=TEST_ADDRESS,
        )

        assert "google_search_url" in result
        assert TEST_PLACE_NAME.replace(" ", "+") in result["google_search_url"]

        assert "google_directions_url" in result
        assert "destination=" in result["google_directions_url"]

    def test_generate_navigation_embeds_with_name_only(self):
        """Verify search URL is generated with name only (no directions)."""
        result = LocationEmbedGenerator.generate(place_name=TEST_PLACE_NAME)

        assert "google_search_url" in result
        # No directions URL without address
        assert "google_directions_url" not in result

    # -------------------------------------------------------------------------
    # Combined Input Tests
    # -------------------------------------------------------------------------

    def test_generate_all_embed_types(self):
        """Verify all embed types are generated with complete input."""
        result = LocationEmbedGenerator.generate(
            latitude=TEST_LATITUDE,
            longitude=TEST_LONGITUDE,
            place_id=TEST_PLACE_ID,
            place_name=TEST_PLACE_NAME,
            address=TEST_ADDRESS,
        )

        # Coordinate-based
        assert "google_maps_embed" in result
        assert "google_maps_static_embed" in result
        assert "google_street_view_embed" in result

        # Place ID-based
        assert "google_places_embed" in result

        # Navigation-based
        assert "google_search_url" in result
        assert "google_directions_url" in result

    # -------------------------------------------------------------------------
    # Generate from Place Data Tests
    # -------------------------------------------------------------------------

    def test_generate_from_place_data(self):
        """Verify generate_from_place_data extracts and uses all fields."""
        place_data = {
            "id": TEST_PLACE_ID,
            "displayName": {"text": TEST_PLACE_NAME},
            "formattedAddress": TEST_ADDRESS,
            "location": {
                "latitude": TEST_LATITUDE,
                "longitude": TEST_LONGITUDE,
            },
        }

        result = LocationEmbedGenerator.generate_from_place_data(place_data)

        # Should have all embed types
        assert "google_maps_embed" in result
        assert "google_places_embed" in result
        assert "google_search_url" in result

    def test_generate_from_place_data_with_minimal_data(self):
        """Verify generate_from_place_data handles minimal data gracefully."""
        place_data = {
            "displayName": {"text": TEST_PLACE_NAME},
        }

        result = LocationEmbedGenerator.generate_from_place_data(place_data)

        # Should only have search URL
        assert "google_search_url" in result
        assert "google_maps_embed" not in result  # No coordinates

    def test_generate_from_place_data_with_empty_data(self):
        """Verify generate_from_place_data handles empty data gracefully."""
        result = LocationEmbedGenerator.generate_from_place_data({})

        # Should return empty dict
        assert result == {}

    # -------------------------------------------------------------------------
    # Edge Cases
    # -------------------------------------------------------------------------

    def test_returns_empty_for_no_inputs(self):
        """Return empty dict when no inputs are provided."""
        result = LocationEmbedGenerator.generate()
        assert result == {}

    def test_handles_zero_coordinates(self):
        """Handle coordinates at (0, 0) - valid location (Gulf of Guinea)."""
        result = LocationEmbedGenerator.generate(latitude=0.0, longitude=0.0)

        # Zero coordinates are falsy but valid - should NOT generate embeds
        # This is intentional as (0, 0) is rarely a real venue location
        assert result == {}

    def test_handles_none_place_name(self):
        """Handle None place_name gracefully."""
        result = LocationEmbedGenerator.generate(
            latitude=TEST_LATITUDE,
            longitude=TEST_LONGITUDE,
            place_name=None,
        )

        # Should have coordinate embeds but no search URL
        assert "google_maps_embed" in result
        assert "google_search_url" not in result


class TestUrlParsingHelpers:
    def test_extract_url_domain_with_scheme(self):
        assert extract_url_domain(EXAMPLE_DOMAIN_URL) == "www.example.com"

    def test_extract_url_domain_without_scheme(self):
        assert extract_url_domain(EXAMPLE_NO_SCHEME_URL) == "example.com"

    def test_extract_url_path_segments(self):
        assert extract_url_path_segments(EXAMPLE_PATH_URL) == ["a", "b"]

    def test_extract_url_path_segments_root(self):
        assert extract_url_path_segments(EXAMPLE_ROOT_URL) == [""]

    def test_extract_id_from_url_prefix(self):
        prefix = f"{SPOTIFY_WEB_BASE}/artist/"
        url = f"{prefix}{VALID_ARTIST_ID}?si=abc123"
        assert extract_id_from_url_prefix(url, prefix) == VALID_ARTIST_ID

    def test_extract_spotify_id_and_type_from_url(self):
        url = f"{SPOTIFY_WEB_BASE}/track/{VALID_TRACK_ID}?si=abc123"
        spotify_id, entity_type = extract_spotify_id_and_type_from_url(
            url,
            SPOTIFY_URL_TOKENS,
            "artist",
        )
        assert spotify_id == VALID_TRACK_ID
        assert entity_type == "track"

    def test_extract_spotify_id_and_type_from_url_fallback(self):
        spotify_id, entity_type = extract_spotify_id_and_type_from_url(
            EXAMPLE_DOMAIN_URL,
            SPOTIFY_URL_TOKENS,
            "artist",
        )
        assert spotify_id == ""
        assert entity_type == "artist"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
