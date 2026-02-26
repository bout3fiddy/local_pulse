"""
Tests for ContextDocumentBuilder and related functions.

Tests the context document building functionality that creates
the single source of truth for enrichment operations.
"""

from local_pulse.pipeline.enrichment.context.context_document import (
    ContextDocumentBuilder,
    append_google_places_section,
    append_soundcloud_section,
    append_spotify_section,
    build_context_document,
)
from local_pulse.pipeline.enrichment.context.formatters import format_pricing


class TestContextDocumentBuilder:
    """Tests for ContextDocumentBuilder class."""

    def test_build_includes_all_sections(self) -> None:
        """All sections present when data is provided."""
        builder = ContextDocumentBuilder()

        result = builder.build(
            poster_text="Join us for a night of music!",
            vision_context={
                "event_type": "concert",
                "overall_theme": "Live Music Night",
                "atmosphere_tags": ["energetic", "vibrant"],
                "genre_hints": ["jazz", "blues"],
                "notable_clues": ["21+", "Cash only"],
            },
            events=[
                {
                    "title": "Jazz Night",
                    "event_datetime": "2024-03-15 20:00",
                    "location": "The Blue Note",
                    "description": "An evening of smooth jazz featuring local artists.",
                    "pricing": {"min": 15, "max": 25, "currency": "EUR"},
                }
            ],
            entities=[{"name": "John Doe", "entity_type": "musical_performer", "confidence": 0.95}],
            scraped_content="Event details from the venue website.",
            user_provided_urls=["https://example.com/event"],
            location_hint="Amsterdam",
            extra_context="Doors open at 7pm",
        )

        # Verify all sections are present
        assert "## EVENT SUMMARY" in result
        assert "## POSTER TEXT" in result
        assert "## USER-PROVIDED CONTEXT" in result
        assert "## EXTERNAL CONTEXT (from websites)" in result
        assert "## ENTITIES" in result
        assert "## NOTABLE CLUES" in result

        # Verify content
        assert "Join us for a night of music!" in result
        assert "Jazz Night" in result
        assert "John Doe" in result
        assert "21+" in result
        assert "Cash only" in result

    def test_build_event_summary_formats_correctly(self) -> None:
        """Event summary formatting includes all event details."""
        builder = ContextDocumentBuilder()

        result = builder.build(
            vision_context={
                "event_type": "concert",
                "overall_theme": "Rock Festival",
                "atmosphere_tags": ["loud", "exciting"],
                "genre_hints": ["rock", "metal"],
            },
            events=[
                {
                    "title": "Summer Rock Fest",
                    "datetime": "2024-07-20 18:00",
                    "location": "Central Park",
                    "schedule": ["18:00 - Opener", "20:00 - Main Act"],
                    "time_info": ["Doors 17:00", "End 23:00"],
                    "pricing": {"min": 50, "max": 100, "currency": "EUR"},
                    "description": "The biggest rock event of the summer!",
                }
            ],
            website_url="https://rockfest.com",
            ticketing_url="https://tickets.rockfest.com",
        )

        assert "## EVENT SUMMARY" in result
        assert "Theme: Rock Festival" in result
        assert "Event Type: concert" in result
        assert "Atmosphere: loud, exciting" in result
        assert "Genre: rock, metal" in result
        assert "Title: Summer Rock Fest" in result
        assert "Date/Time: 2024-07-20 18:00" in result
        assert "Location: Central Park" in result
        assert "Schedule: 18:00 - Opener, 20:00 - Main Act" in result
        assert "Time Details: Doors 17:00, End 23:00" in result
        assert "Website: https://rockfest.com" in result
        assert "Ticketing: https://tickets.rockfest.com" in result
        assert "Description: The biggest rock event of the summer!" in result

    def test_build_includes_headliner_marker(self) -> None:
        """Headliner should be tagged in event summary and entity list."""
        builder = ContextDocumentBuilder()

        result = builder.build(
            events=[{"title": "Showcase"}],
            entities=[
                {
                    "name": "Main Artist",
                    "entity_type": "musical_performer",
                    "importance_score": 0.9,
                    "confidence": 0.95,
                },
                {
                    "name": "Support Act",
                    "entity_type": "musical_performer",
                    "importance_score": 0.2,
                    "confidence": 0.8,
                },
            ],
        )

        assert "Headliner: Main Artist" in result
        assert "- Main Artist [HEADLINER]" in result

    def test_build_with_empty_inputs(self) -> None:
        """Handles empty/None inputs gracefully."""
        builder = ContextDocumentBuilder()

        # All defaults/empty values
        result = builder.build()

        # Should return empty or minimal document without errors
        assert isinstance(result, str)

        # Test with None values explicitly
        result_with_nones = builder.build(
            poster_text="",
            vision_result=None,
            vision_context=None,
            events=None,
            entities=None,
            scraped_content="",
            user_provided_urls=None,
            location_hint=None,
            extra_context=None,
            enriched_entities=None,
            website_url=None,
            event_page_content="",
        )

        assert isinstance(result_with_nones, str)
        # Empty inputs should not produce sections
        assert "## POSTER TEXT" not in result_with_nones
        assert "## ENTITIES" not in result_with_nones

    def test_format_pricing_free_event(self) -> None:
        """Formats 'Free' correctly for free events."""
        pricing = {"free": True}
        result = format_pricing(pricing)

        assert result == "Free"

    def test_format_pricing_range(self) -> None:
        """Formats price range correctly."""
        # EUR currency
        pricing = {"min": 10, "max": 25, "currency": "EUR"}
        result = format_pricing(pricing)

        assert result == "€10 - €25"

        # With details
        pricing_with_details = {
            "min": 15,
            "max": 30,
            "currency": "EUR",
            "details": "VIP tickets available",
        }
        result_with_details = format_pricing(pricing_with_details)

        assert "€15 - €30" in result_with_details
        assert "VIP tickets available" in result_with_details

    def test_format_pricing_single_amount(self) -> None:
        """Formats single amount correctly."""
        pricing = {"amount": 20, "currency": "EUR"}
        result = format_pricing(pricing)

        assert result == "€20"

        # Test with only min price
        pricing_min_only = {"min": 15, "currency": "EUR"}
        result_min = format_pricing(pricing_min_only)

        assert result_min == "From €15"

        # Test with only max price
        pricing_max_only = {"max": 50, "currency": "EUR"}
        result_max = format_pricing(pricing_max_only)

        assert result_max == "Up to €50"

    def test_format_pricing_with_non_eur_currency(self) -> None:
        """Formats pricing with non-EUR currency correctly."""
        pricing = {"amount": 30, "currency": "USD"}
        result = format_pricing(pricing)

        assert result == "USD30"

    def test_format_pricing_empty_returns_empty(self) -> None:
        """Returns empty string for pricing with no price info."""
        pricing: dict[str, str] = {"currency": "EUR"}
        result = format_pricing(pricing)

        assert result == ""

    def test_build_entity_section_with_enriched_data(self) -> None:
        """Includes enriched entity data in entity section."""
        builder = ContextDocumentBuilder()

        enriched_entities = [
            {
                "name": "DJ Shadow",
                "entity_type": "musical_performer",
                "confidence": 0.98,
                "description": "American DJ and record producer known for instrumental hip hop.",
                "spotify": {"artist_url": "https://open.spotify.com/artist/123"},
            },
            {
                "name": "Paradiso",
                "entity_type": "venue",
                "confidence": 0.95,
                "google_places": {
                    "website": "https://paradiso.nl",
                    "address": "Weteringschans 6-8, Amsterdam",
                    "rating": 4.6,
                    "user_rating_count": 1200,
                },
            },
        ]

        result = builder.build(enriched_entities=enriched_entities)

        assert "## ENTITIES" in result
        assert "DJ Shadow" in result
        assert "musical_performer" in result
        assert "98% confidence" in result
        assert "American DJ and record producer" in result
        assert "Spotify:" in result

        assert "Paradiso" in result
        assert "venue" in result
        assert "95% confidence" in result
        assert "Website: https://paradiso.nl" in result
        assert "Address: Weteringschans 6-8, Amsterdam" in result
        assert "Rating: 4.6/5 (1200 reviews)" in result

    def test_build_entity_section_includes_known_urls(self) -> None:
        """Known URLs from vision entities should appear as social links."""
        builder = ContextDocumentBuilder()

        result = builder.build(
            entities=[
                {
                    "name": "Local Org",
                    "entity_type": "organization",
                    "confidence": 0.9,
                    "known_urls": {"website": "https://local.org"},
                }
            ]
        )

        assert "Social Media:" in result
        assert "website: https://local.org" in result

    def test_build_entity_section_prefers_enriched_over_raw(self) -> None:
        """Enriched entities take precedence over raw entities."""
        builder = ContextDocumentBuilder()

        raw_entities = [{"name": "Raw Artist", "entity_type": "performer", "confidence": 0.5}]
        enriched_entities = [
            {"name": "Enriched Artist", "entity_type": "musical_performer", "confidence": 0.95}
        ]

        result = builder.build(entities=raw_entities, enriched_entities=enriched_entities)

        # Should use enriched, not raw
        assert "Enriched Artist" in result
        assert "Raw Artist" not in result

    def test_build_user_context_single_url(self) -> None:
        """User context formats single URL correctly."""
        builder = ContextDocumentBuilder()

        result = builder.build(
            user_provided_urls=["https://example.com/event"],
            location_hint="Berlin",
            extra_context="Bring ID",
            website_url="https://example.com/site",
        )

        assert "## USER-PROVIDED CONTEXT" in result
        assert "URL: https://example.com/event" in result
        assert "Location hint: Berlin" in result
        assert "Additional context: Bring ID" in result
        assert "Website URL: https://example.com/site" in result

    def test_build_user_context_multiple_urls(self) -> None:
        """User context formats multiple URLs correctly."""
        builder = ContextDocumentBuilder()

        result = builder.build(
            user_provided_urls=[
                "https://example.com/event1",
                "https://example.com/event2",
            ]
        )

        assert "## USER-PROVIDED CONTEXT" in result
        assert "URLs (2):" in result
        assert "- https://example.com/event1" in result
        assert "- https://example.com/event2" in result

    def test_build_notable_clues_formats_correctly(self) -> None:
        """Notable clues section formats as bullet list."""
        builder = ContextDocumentBuilder()

        result = builder.build(
            vision_context={
                "notable_clues": ["21+ only", "No refunds", "Outdoor event"],
            }
        )

        assert "## NOTABLE CLUES" in result
        assert "- 21+ only" in result
        assert "- No refunds" in result
        assert "- Outdoor event" in result

    def test_build_external_context_raw_content(self) -> None:
        """External context section includes raw scraped content."""
        builder = ContextDocumentBuilder()

        result = builder.build(scraped_content="This is scraped content from the venue website.")

        assert "## EXTERNAL CONTEXT (from websites)" in result
        assert "This is scraped content from the venue website." in result

    def test_build_event_page_content(self) -> None:
        """Event page content section is included."""
        builder = ContextDocumentBuilder()

        result = builder.build(
            event_page_content="Detailed event information from the event-specific page."
        )

        assert "## EVENT PAGE DETAILS" in result
        assert "Detailed event information" in result

    def test_update_with_enrichment_updates_entities(self) -> None:
        """Enrichment update correctly updates entity section."""
        builder = ContextDocumentBuilder()

        # Create initial context doc
        initial_doc = builder.build(
            poster_text="Original poster text",
            entities=[{"name": "Unknown Artist", "entity_type": "performer", "confidence": 0.5}],
        )

        assert "Unknown Artist" in initial_doc

        # Update with enriched entities
        enriched_entities = [
            {
                "name": "Known Artist",
                "entity_type": "musical_performer",
                "confidence": 0.99,
                "description": "Famous musician with many albums.",
            }
        ]

        updated_doc = builder.update_with_enrichment(
            existing_context_doc=initial_doc,
            enriched_entities=enriched_entities,
        )

        # Original content preserved
        assert "Original poster text" in updated_doc

        # Entities updated
        assert "Known Artist" in updated_doc
        assert "Famous musician" in updated_doc

    def test_update_with_enrichment_adds_additional_content(self) -> None:
        """Enrichment update adds additional scraped content."""
        builder = ContextDocumentBuilder()

        initial_doc = builder.build(poster_text="Event poster")

        updated_doc = builder.update_with_enrichment(
            existing_context_doc=initial_doc,
            enriched_entities=[],
            additional_scraped_content="More details from the event page.",
        )

        assert "## ADDITIONAL CONTEXT (from event page)" in updated_doc
        assert "More details from the event page." in updated_doc

    def test_update_with_enrichment_preserves_header_when_entities_first(self) -> None:
        """Header prefix is preserved when ENTITIES is the first section."""
        builder = ContextDocumentBuilder()

        # Create a document where ENTITIES is the first section
        initial_doc = "## ENTITIES\n- name: Old Artist\n  entity_type: performer"

        enriched_entities = [
            {
                "name": "New Artist",
                "entity_type": "musical_performer",
                "confidence": 0.95,
            }
        ]

        updated_doc = builder.update_with_enrichment(
            existing_context_doc=initial_doc,
            enriched_entities=enriched_entities,
        )

        # Document should start with "## " prefix, not just "ENTITIES"
        assert updated_doc.startswith("## ENTITIES"), (
            f"Document should start with '## ENTITIES' but got: {updated_doc[:50]!r}"
        )
        assert "New Artist" in updated_doc


class TestAppendSpotifySection:
    """Tests for append_spotify_section function."""

    def test_append_spotify_section_formats_correctly(self) -> None:
        """Spotify section includes all relevant data."""
        context_doc = "## EVENT SUMMARY\nTest event"

        spotify_data = {
            "external_urls": {"spotify": "https://open.spotify.com/artist/abc123"},
            "embed_urls": {"spotify_embed": "https://open.spotify.com/embed/artist/abc123"},
            "genres": ["electronic", "house"],
            "followers": {"total": 50000},
            "popularity": 75,
            "top_tracks": {
                "tracks": [
                    {
                        "name": "Track One",
                        "popularity": 80,
                        "album": {"name": "Album A"},
                    },
                    {
                        "name": "Track Two",
                        "popularity": 70,
                        "album": {"name": "Album B"},
                    },
                ]
            },
        }

        result = append_spotify_section(context_doc, "Test Artist", spotify_data)

        assert "=== SPOTIFY: Test Artist ===" in result
        assert "Artist URL: https://open.spotify.com/artist/abc123" in result
        assert "Embed URL: https://open.spotify.com/embed/artist/abc123" in result
        assert "Genres: electronic, house" in result
        assert "Followers: 50,000" in result
        assert "Popularity: 75/100" in result
        assert "Track One" in result
        assert "Album A" in result

    def test_append_spotify_section_empty_data_returns_unchanged(self) -> None:
        """Empty spotify data returns context doc unchanged."""
        context_doc = "## EVENT SUMMARY\nTest event"

        result = append_spotify_section(context_doc, "Artist", {})

        assert result == context_doc

    def test_append_spotify_section_none_data_returns_unchanged(self) -> None:
        """None spotify data returns context doc unchanged."""
        context_doc = "## EVENT SUMMARY\nTest event"

        result = append_spotify_section(context_doc, "Artist", None)  # type: ignore[arg-type]

        assert result == context_doc

    def test_append_spotify_section_constructs_embed_url(self) -> None:
        """Constructs embed URL from main URL if not provided."""
        context_doc = "## EVENT SUMMARY\nTest"

        spotify_data = {
            "external_urls": {"spotify": "https://open.spotify.com/artist/xyz"},
        }

        result = append_spotify_section(context_doc, "Artist", spotify_data)

        assert "Embed URL: https://open.spotify.com/embed/artist/xyz" in result

    def test_append_spotify_section_handles_direct_url_key(self) -> None:
        """Handles spotify data with direct url key (enriched entity structure)."""
        context_doc = "## EVENT SUMMARY\nTest"

        spotify_data = {
            "url": "https://open.spotify.com/artist/direct123",
            "embed_url": "https://open.spotify.com/embed/artist/direct123",
            "genres": ["pop"],
        }

        result = append_spotify_section(context_doc, "Artist", spotify_data)

        assert "Artist URL: https://open.spotify.com/artist/direct123" in result
        assert "Genres: pop" in result

    def test_append_spotify_section_handles_list_top_tracks(self) -> None:
        """Handles top_tracks as a list instead of dict."""
        context_doc = "## EVENT SUMMARY\nTest"

        spotify_data = {
            "url": "https://open.spotify.com/artist/test",
            "top_tracks": [
                {"name": "Song A", "popularity": 90},
                {"name": "Song B", "popularity": 85},
            ],
        }

        result = append_spotify_section(context_doc, "Artist", spotify_data)

        assert "Song A" in result
        assert "Song B" in result

    def test_append_spotify_section_limits_top_tracks(self) -> None:
        """Limits top tracks to 5."""
        context_doc = "## EVENT SUMMARY\nTest"

        spotify_data = {
            "url": "https://open.spotify.com/artist/test",
            "top_tracks": {
                "tracks": [{"name": f"Track {i}", "popularity": 90 - i} for i in range(10)]
            },
        }

        result = append_spotify_section(context_doc, "Artist", spotify_data)

        assert "Track 0" in result
        assert "Track 4" in result
        assert "Track 5" not in result  # Should be cut off


class TestAppendSoundCloudSection:
    """Tests for append_soundcloud_section function."""

    def test_append_soundcloud_section_formats_correctly(self) -> None:
        context_doc = "## EVENT SUMMARY\nTest event"
        soundcloud_data = {
            "url": "https://soundcloud.com/test-artist",
            "embed": {"url": "https://w.soundcloud.com/player/?url=test-artist"},
            "followers_count": 1200,
            "track_count": 45,
            "playlist_count": 3,
            "public_favorites_count": 200,
            "reposts_count": 50,
            "city": "Amsterdam",
            "country": "NL",
            "description": "Artist profile text.",
            "top_tracks": [
                {"title": "Track A", "genre": "House"},
                {"name": "Track B"},
            ],
        }

        result = append_soundcloud_section(context_doc, "Test Artist", soundcloud_data)

        assert "=== SOUNDCLOUD: Test Artist ===" in result
        assert "Profile URL: https://soundcloud.com/test-artist" in result
        assert "Embed URL: https://w.soundcloud.com/player/?url=test-artist" in result
        assert "Followers: 1,200" in result
        assert "Location: Amsterdam, NL" in result
        assert "Top Tracks:" in result
        assert "Track A (genre: House)" in result
        assert "Track B" in result

    def test_append_soundcloud_section_empty_data_returns_unchanged(self) -> None:
        context_doc = "## EVENT SUMMARY\nTest event"
        result = append_soundcloud_section(context_doc, "Artist", {})
        assert result == context_doc


class TestAppendGooglePlacesSection:
    """Tests for append_google_places_section function."""

    def test_append_google_places_section_formats_correctly(self) -> None:
        """Google Places section includes all venue data."""
        context_doc = "## EVENT SUMMARY\nTest event"

        places_data = {
            "address": "123 Main St, Amsterdam",
            "website": "https://venue.com",
            "phone_international": "+31 20 123 4567",
            "rating": 4.5,
            "user_rating_count": 500,
            "google_maps_uri": "https://maps.google.com/?cid=123",
            "editorial_summary": "A popular music venue in the city center.",
            "types": ["night_club", "bar", "establishment"],
        }

        result = append_google_places_section(context_doc, "Test Venue", places_data)

        assert "=== GOOGLE_PLACES: Test Venue ===" in result
        assert "Address: 123 Main St, Amsterdam" in result
        assert "Website: https://venue.com" in result
        assert "Phone: +31 20 123 4567" in result
        assert "Rating: 4.5/5 (500 reviews)" in result
        assert "Google Maps: https://maps.google.com/?cid=123" in result
        assert "Description: A popular music venue" in result
        assert "Type: Night Club, Bar, Establishment" in result

    def test_append_google_places_section_empty_data_returns_unchanged(self) -> None:
        """Empty places data returns context doc unchanged."""
        context_doc = "## EVENT SUMMARY\nTest event"

        result = append_google_places_section(context_doc, "Venue", {})

        assert result == context_doc

    def test_append_google_places_section_none_data_returns_unchanged(self) -> None:
        """None places data returns context doc unchanged."""
        context_doc = "## EVENT SUMMARY\nTest event"

        result = append_google_places_section(context_doc, "Venue", None)  # type: ignore[arg-type]

        assert result == context_doc

    def test_append_google_places_section_alternative_keys(self) -> None:
        """Handles alternative key names from raw API response."""
        context_doc = "## EVENT SUMMARY\nTest"

        # Using alternative key names from raw Google Places API response
        places_data = {
            "formattedAddress": "456 Other St, Berlin",
            "websiteUri": "https://other-venue.com",
            "internationalPhoneNumber": "+49 30 123 4567",
            "googleMapsUri": "https://maps.google.com/?cid=456",
            "userRatingCount": 300,
            "rating": 4.2,
        }

        result = append_google_places_section(context_doc, "Other Venue", places_data)

        assert "Address: 456 Other St, Berlin" in result
        assert "Website: https://other-venue.com" in result
        assert "Phone: +49 30 123 4567" in result
        assert "Rating: 4.2/5 (300 reviews)" in result

    def test_append_google_places_section_rating_without_count(self) -> None:
        """Formats rating without review count if not available."""
        context_doc = "## EVENT SUMMARY\nTest"

        places_data = {
            "address": "789 Test St",
            "rating": 4.0,
        }

        result = append_google_places_section(context_doc, "Venue", places_data)

        assert "Rating: 4.0/5" in result
        assert "reviews" not in result

    def test_append_google_places_section_limits_types(self) -> None:
        """Limits venue types to 5."""
        context_doc = "## EVENT SUMMARY\nTest"

        places_data = {
            "address": "Test Address",
            "types": ["type1", "type2", "type3", "type4", "type5", "type6", "type7"],
        }

        result = append_google_places_section(context_doc, "Venue", places_data)

        assert "Type1" in result
        assert "Type5" in result
        assert "Type6" not in result


class TestBuildContextDocumentFunction:
    """Tests for the convenience function build_context_document."""

    def test_build_context_document_creates_document(self) -> None:
        """Convenience function creates context document."""
        result = build_context_document(
            poster_text="Test poster text",
            events=[{"title": "Test Event"}],
        )

        assert "## POSTER TEXT" in result
        assert "Test poster text" in result
        assert "Test Event" in result

    def test_build_context_document_accepts_all_parameters(self) -> None:
        """Convenience function accepts all builder parameters."""
        result = build_context_document(
            poster_text="Poster",
            vision_result={"test": "data"},
            vision_context={"event_type": "concert"},
            events=[{"title": "Event"}],
            entities=[{"name": "Entity", "entity_type": "performer", "confidence": 0.9}],
            scraped_content="Scraped",
            user_provided_urls=["https://example.com"],
            location_hint="Amsterdam",
            extra_context="Extra",
            enriched_entities=None,
            website_url="https://event.com",
            event_page_content="Page content",
        )

        assert isinstance(result, str)
        assert len(result) > 0


class TestContextDocumentBuilderPrivateMethods:
    """Tests for private helper methods (via public interface where applicable)."""

    def test_extract_raw_content_from_context_doc(self) -> None:
        """Extracts external content from existing context doc."""
        builder = ContextDocumentBuilder()

        # Create a context doc with external content
        existing_doc = """## EVENT SUMMARY
Event details

## EXTERNAL CONTEXT (from websites)
FROM USER URL: https://example.com
Event information scraped from the website.

## ENTITIES
- Artist (performer)"""

        # Build with existing context doc as scraped content
        # The builder should extract and preserve the external content
        result = builder.build(scraped_content=existing_doc)

        assert "FROM USER URL" in result or "EXTERNAL CONTEXT" in result

    def test_format_social_media_links(self) -> None:
        """Formats social media links correctly."""
        builder = ContextDocumentBuilder()

        # Test via entity section
        entities = [
            {
                "name": "Artist",
                "entity_type": "performer",
                "confidence": 0.9,
                "social_media": {
                    "instagram": {"url": "https://instagram.com/artist"},
                    "twitter": {"url": "https://twitter.com/artist"},
                },
            }
        ]

        result = builder.build(entities=entities)

        assert "Social Media:" in result
        assert "instagram: https://instagram.com/artist" in result

    def test_format_social_media_string_url(self) -> None:
        """Handles social media as direct string URL."""
        builder = ContextDocumentBuilder()

        entities = [
            {
                "name": "Artist",
                "entity_type": "performer",
                "confidence": 0.9,
                "social_media": {
                    "facebook": "https://facebook.com/artist",
                },
            }
        ]

        result = builder.build(entities=entities)

        assert "facebook: https://facebook.com/artist" in result
