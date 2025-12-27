"""
Tests for View Models - template context preparation.

Tests the dataclasses and factory functions in view_models.py that
encapsulate template context building logic.
"""

from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

import pytest

from apps.frontend.models import (
    Entity,
    Event,
    EventDetail,
    EventSummary,
    FilterOptions,
    Poster,
    VisionContext,
)
from apps.frontend.services.event_service import ActiveFilters, build_active_filters
from apps.frontend.services.view_models import (
    BaseTemplateContext,
    EventPageContext,
    LandingPageContext,
    create_event_page_context,
    create_landing_page_context,
)

# Amsterdam timezone for consistency
AMSTERDAM_TZ = ZoneInfo("Europe/Amsterdam")


# =============================================================================
# Helper functions for creating test objects
# =============================================================================


def create_test_poster(
    poster_id: str = "test-poster-123",
    file_path: str = "/path/to/poster.jpg",
    status: str = "compiled",
) -> Poster:
    """Create a test Poster object."""
    return Poster(
        poster_id=poster_id,
        file_path=file_path,
        status=status,
    )


def create_test_event(
    event_id: str = "test-event-123",
    title: str = "Test Event",
    event_datetime: Optional[datetime] = None,
) -> Event:
    """Create a test Event object."""
    return Event(
        event_id=event_id,
        title=title,
        event_datetime=event_datetime or datetime.now(AMSTERDAM_TZ),
    )


def create_test_entity(
    entity_id: str = "test-entity-123",
    name: str = "Test Entity",
    entity_type: str = "Musician",
) -> Entity:
    """Create a test Entity object."""
    return Entity(
        entity_id=entity_id,
        name=name,
        entity_type=entity_type,
    )


def create_test_event_summary(
    poster_id: str = "test-poster-123",
    title: str = "Test Event",
) -> EventSummary:
    """Create a test EventSummary object."""
    return EventSummary(
        poster_id=poster_id,
        title=title,
        poster_url="/static/test.jpg",
    )


def create_test_event_detail(
    poster_id: str = "test-poster-123",
    title: str = "Test Event",
) -> EventDetail:
    """Create a test EventDetail object."""
    return EventDetail(
        poster=create_test_poster(poster_id=poster_id),
        event=create_test_event(event_id=poster_id, title=title),
        performers=[create_test_entity()],
        venue=create_test_entity(entity_type="Venue", name="Test Venue"),
        poster_url="/static/test.jpg",
        vision_context=VisionContext(event_type="music"),
    )


# =============================================================================
# Tests for BaseTemplateContext
# =============================================================================


class TestBaseTemplateContext:
    """Tests for the BaseTemplateContext dataclass."""

    def test_create_with_all_fields(self) -> None:
        """BaseTemplateContext should store all fields."""
        context = BaseTemplateContext(
            site_name="Test Site",
            site_url="https://example.com",
            ingestion_api_url="https://api.example.com",
            supabase_url="https://supabase.example.com",
            supabase_anon_key="test-key",
            google_places_api_key="gplaces-key",
        )

        assert context.site_name == "Test Site"
        assert context.site_url == "https://example.com"
        assert context.ingestion_api_url == "https://api.example.com"
        assert context.supabase_url == "https://supabase.example.com"
        assert context.supabase_anon_key == "test-key"
        assert context.google_places_api_key == "gplaces-key"

    def test_create_with_minimal_fields(self) -> None:
        """BaseTemplateContext should work with only site_name."""
        context = BaseTemplateContext(site_name="Minimal Site")

        assert context.site_name == "Minimal Site"
        assert context.site_url == ""
        assert context.ingestion_api_url == ""

    def test_to_dict(self) -> None:
        """to_dict should return all fields as a dictionary."""
        context = BaseTemplateContext(
            site_name="Test Site",
            site_url="https://example.com",
            ingestion_api_url="https://api.example.com",
            supabase_url="https://supabase.example.com",
            supabase_anon_key="test-key",
            google_places_api_key="gplaces-key",
        )

        result = context.to_dict()

        assert isinstance(result, dict)
        assert result["site_name"] == "Test Site"
        assert result["site_url"] == "https://example.com"
        assert result["ingestion_api_url"] == "https://api.example.com"
        assert result["supabase_url"] == "https://supabase.example.com"
        assert result["supabase_anon_key"] == "test-key"
        assert result["google_places_api_key"] == "gplaces-key"


# =============================================================================
# Tests for LandingPageContext
# =============================================================================


class TestLandingPageContext:
    """Tests for the LandingPageContext dataclass."""

    def test_create_with_all_fields(self) -> None:
        """LandingPageContext should store all fields."""
        base = BaseTemplateContext(site_name="Test Site")
        events = [create_test_event_summary()]
        resolved_slugs = {"test-poster-123": "test-event"}
        filter_options = FilterOptions(cities=["Utrecht", "Amsterdam"])
        active_filters = {"city": "Utrecht", "event_type": None}

        context = LandingPageContext(
            events=events,
            resolved_slugs=resolved_slugs,
            filter_options=filter_options,
            active_filters=active_filters,
            has_active_filters=True,
            base=base,
        )

        assert len(context.events) == 1
        assert context.resolved_slugs == resolved_slugs
        assert context.filter_options.cities == ["Utrecht", "Amsterdam"]
        assert context.active_filters["city"] == "Utrecht"
        assert context.has_active_filters is True
        assert context.base.site_name == "Test Site"

    def test_to_dict_includes_base_context(self) -> None:
        """to_dict should include both landing page and base context fields."""
        base = BaseTemplateContext(
            site_name="Test Site",
            site_url="https://example.com",
        )
        events = [create_test_event_summary()]
        resolved_slugs = {"test-poster-123": "test-event"}
        filter_options = FilterOptions(cities=["Utrecht"])

        context = LandingPageContext(
            events=events,
            resolved_slugs=resolved_slugs,
            filter_options=filter_options,
            active_filters={},
            has_active_filters=False,
            base=base,
        )

        result = context.to_dict()

        # Base context fields
        assert result["site_name"] == "Test Site"
        assert result["site_url"] == "https://example.com"

        # Landing page specific fields
        assert "events" in result
        assert "resolved_slugs" in result
        assert "filter_options" in result
        assert "active_filters" in result
        assert result["has_active_filters"] is False


class TestCreateLandingPageContext:
    """Tests for the create_landing_page_context factory function."""

    def test_create_from_active_filters_object(self) -> None:
        """create_landing_page_context should accept ActiveFilters object."""
        base = BaseTemplateContext(site_name="Test Site")
        events = [create_test_event_summary()]
        resolved_slugs = {"test-poster-123": "test-event"}
        filter_options = FilterOptions()
        active_filters = build_active_filters(city="Utrecht", genre="jazz")

        context = create_landing_page_context(
            events=events,
            resolved_slugs=resolved_slugs,
            filter_options=filter_options,
            active_filters=active_filters,
            base=base,
        )

        assert context.active_filters["city"] == "Utrecht"
        assert context.active_filters["genre"] == "jazz"
        assert context.has_active_filters is True

    def test_create_with_empty_filters(self) -> None:
        """create_landing_page_context should handle no active filters."""
        base = BaseTemplateContext(site_name="Test Site")
        events = []
        resolved_slugs = {}
        filter_options = FilterOptions()
        active_filters = build_active_filters()  # No filters

        context = create_landing_page_context(
            events=events,
            resolved_slugs=resolved_slugs,
            filter_options=filter_options,
            active_filters=active_filters,
            base=base,
        )

        assert context.has_active_filters is False


# =============================================================================
# Tests for EventPageContext
# =============================================================================


class TestEventPageContext:
    """Tests for the EventPageContext dataclass."""

    def test_create_with_all_fields(self) -> None:
        """EventPageContext should store all fields."""
        base = BaseTemplateContext(site_name="Test Site")
        poster = create_test_poster()
        event = create_test_event()
        performers = [create_test_entity()]
        venue = create_test_entity(entity_type="Venue", name="Test Venue")
        vision_context = VisionContext(event_type="music")

        context = EventPageContext(
            poster=poster,
            event=event,
            performers=performers,
            venue=venue,
            poster_url="/static/test.jpg",
            vision_context=vision_context,
            canonical_url="https://example.com/events/utrecht/test-event/",
            base=base,
        )

        assert context.poster.poster_id == "test-poster-123"
        assert context.event.title == "Test Event"
        assert len(context.performers) == 1
        assert context.venue.name == "Test Venue"
        assert context.poster_url == "/static/test.jpg"
        assert context.vision_context.event_type == "music"
        assert context.canonical_url == "https://example.com/events/utrecht/test-event/"

    def test_to_dict_includes_base_context(self) -> None:
        """to_dict should include both event page and base context fields."""
        base = BaseTemplateContext(
            site_name="Test Site",
            site_url="https://example.com",
        )
        poster = create_test_poster()
        event = create_test_event()

        context = EventPageContext(
            poster=poster,
            event=event,
            performers=[],
            venue=None,
            poster_url="/static/test.jpg",
            vision_context=None,
            canonical_url="https://example.com/event/123/",
            base=base,
        )

        result = context.to_dict()

        # Base context fields
        assert result["site_name"] == "Test Site"
        assert result["site_url"] == "https://example.com"

        # Event page specific fields
        assert "poster" in result
        assert "event" in result
        assert "performers" in result
        assert "venue" in result
        assert result["canonical_url"] == "https://example.com/event/123/"

    def test_from_event_detail_class_method(self) -> None:
        """from_event_detail should create context from EventDetail object."""
        base = BaseTemplateContext(site_name="Test Site")
        event_detail = create_test_event_detail(title="Concert Tonight")

        context = EventPageContext.from_event_detail(
            event_detail=event_detail,
            canonical_url="https://example.com/events/utrecht/concert-tonight/",
            base=base,
        )

        assert context.event.title == "Concert Tonight"
        assert context.venue is not None
        assert context.venue.name == "Test Venue"
        assert len(context.performers) == 1
        assert context.vision_context.event_type == "music"


class TestCreateEventPageContext:
    """Tests for the create_event_page_context factory function."""

    def test_create_from_event_detail(self) -> None:
        """create_event_page_context should create context from EventDetail."""
        base = BaseTemplateContext(site_name="Test Site")
        event_detail = create_test_event_detail(title="Jazz Night")

        context = create_event_page_context(
            event_detail=event_detail,
            canonical_url="https://example.com/events/utrecht/jazz-night/",
            base=base,
        )

        assert context.event.title == "Jazz Night"
        assert context.canonical_url == "https://example.com/events/utrecht/jazz-night/"

    def test_create_without_venue(self) -> None:
        """create_event_page_context should handle events without venue."""
        base = BaseTemplateContext(site_name="Test Site")
        event_detail = EventDetail(
            poster=create_test_poster(),
            event=create_test_event(),
            performers=[],
            venue=None,  # No venue
            poster_url="/static/test.jpg",
            vision_context=None,
        )

        context = create_event_page_context(
            event_detail=event_detail,
            canonical_url="https://example.com/event/123/",
            base=base,
        )

        assert context.venue is None

    def test_create_without_vision_context(self) -> None:
        """create_event_page_context should handle events without vision context."""
        base = BaseTemplateContext(site_name="Test Site")
        event_detail = EventDetail(
            poster=create_test_poster(),
            event=create_test_event(),
            performers=[],
            venue=None,
            poster_url="/static/test.jpg",
            vision_context=None,  # No vision context
        )

        context = create_event_page_context(
            event_detail=event_detail,
            canonical_url="https://example.com/event/123/",
            base=base,
        )

        assert context.vision_context is None


# =============================================================================
# Integration tests
# =============================================================================


class TestViewModelsIntegration:
    """Integration tests for view models working together."""

    def test_landing_page_context_can_be_passed_to_template(self) -> None:
        """LandingPageContext.to_dict() should produce a valid template context."""
        base = BaseTemplateContext(
            site_name="Local Pulse",
            site_url="https://localpulse.nl",
            ingestion_api_url="https://api.localpulse.nl",
        )
        events = [
            create_test_event_summary(poster_id="1", title="Event 1"),
            create_test_event_summary(poster_id="2", title="Event 2"),
        ]
        resolved_slugs = {"1": "event-1", "2": "event-2"}
        filter_options = FilterOptions(
            cities=["Utrecht", "Amsterdam"],
            event_types=["music", "art"],
        )
        active_filters = build_active_filters(city="Utrecht")

        context = create_landing_page_context(
            events=events,
            resolved_slugs=resolved_slugs,
            filter_options=filter_options,
            active_filters=active_filters,
            base=base,
        )

        template_context = context.to_dict()

        # Should have all required template variables
        assert template_context["site_name"] == "Local Pulse"
        assert template_context["site_url"] == "https://localpulse.nl"
        assert len(template_context["events"]) == 2
        assert template_context["resolved_slugs"]["1"] == "event-1"
        assert template_context["has_active_filters"] is True
        assert template_context["active_filters"]["city"] == "Utrecht"

    def test_event_page_context_can_be_passed_to_template(self) -> None:
        """EventPageContext.to_dict() should produce a valid template context."""
        base = BaseTemplateContext(
            site_name="Local Pulse",
            site_url="https://localpulse.nl",
        )
        event_detail = create_test_event_detail(title="Jazz Night at Tivoli")

        context = create_event_page_context(
            event_detail=event_detail,
            canonical_url="https://localpulse.nl/events/utrecht/jazz-night-at-tivoli/",
            base=base,
        )

        template_context = context.to_dict()

        # Should have all required template variables
        assert template_context["site_name"] == "Local Pulse"
        assert template_context["site_url"] == "https://localpulse.nl"
        assert template_context["event"].title == "Jazz Night at Tivoli"
        assert template_context["poster"] is not None
        assert template_context["canonical_url"] == "https://localpulse.nl/events/utrecht/jazz-night-at-tivoli/"
