"""Tests for frontend view model helpers."""

from __future__ import annotations

from apps.frontend.models import Entity, Event, EventDetail, EventSummary, FilterOptions, Poster
from apps.frontend.services.event_service import ActiveFilters
from apps.frontend.services.view_models import (
    BaseTemplateContext,
    EventPageContext,
    LandingPageContext,
    create_base_context,
    create_event_page_context,
    create_landing_page_context,
)


def _make_event_summary(poster_id: str) -> EventSummary:
    return EventSummary(
        poster_id=poster_id,
        title=f"Event {poster_id}",
        poster_url=f"/api/posters/{poster_id}.jpg",
    )


def _make_event_detail() -> EventDetail:
    poster = Poster(
        poster_id="poster-1",
        file_path="storage/posters/one.jpg",
        status="compiled",
        poster_text="Poster",
    )
    event = Event(event_id="event-1", title="Show", location="Venue, City")
    performers = [Entity(entity_id="1", name="Artist", entity_type="Performer")]
    venue = Entity(entity_id="2", name="Club", entity_type="Venue")
    return EventDetail(
        poster=poster,
        event=event,
        performers=performers,
        venue=venue,
        poster_url="/api/posters/one.jpg",
    )


def test_base_template_context_to_dict() -> None:
    context = BaseTemplateContext(
        site_name="Local Pulse",
        site_url="https://example.com",
        ingestion_api_url="https://api.example.com",
        supabase_url="https://db.example.com",
        supabase_anon_key="anon",
        google_places_api_key="gkey",
    )

    payload = context.to_dict()

    assert payload["site_name"] == "Local Pulse"
    assert payload["site_url"] == "https://example.com"
    assert payload["ingestion_api_url"] == "https://api.example.com"
    assert payload["supabase_url"] == "https://db.example.com"
    assert payload["supabase_anon_key"] == "anon"
    assert payload["google_places_api_key"] == "gkey"


def test_create_base_context() -> None:
    context = create_base_context(
        site_name="Local Pulse",
        site_url="https://example.com",
        ingestion_api_url="https://api.example.com",
        supabase_url="https://db.example.com",
        supabase_anon_key="anon",
        google_places_api_key="gkey",
    )

    assert isinstance(context, BaseTemplateContext)
    assert context.site_name == "Local Pulse"


def test_create_landing_page_context() -> None:
    base = BaseTemplateContext(site_name="Local Pulse")
    events = [_make_event_summary("1"), _make_event_summary("2")]
    filters = FilterOptions(cities=["Amsterdam"], event_types=["music"], genres=[], venues=[])
    active_filters = ActiveFilters(filters={"city": "amsterdam"}, has_active=True)

    context = create_landing_page_context(
        events=events,
        resolved_slugs={"1": "event-1"},
        filter_options=filters,
        active_filters=active_filters,
        base=base,
    )

    assert isinstance(context, LandingPageContext)
    payload = context.to_dict()
    assert payload["site_name"] == "Local Pulse"
    assert payload["events"] == events
    assert payload["resolved_slugs"]["1"] == "event-1"
    assert payload["has_active_filters"] is True


def test_event_page_context_from_event_detail() -> None:
    base = BaseTemplateContext(site_name="Local Pulse")
    detail = _make_event_detail()

    context = EventPageContext.from_event_detail(
        event_detail=detail,
        canonical_url="https://example.com/events/one",
        base=base,
    )

    assert isinstance(context, EventPageContext)
    payload = context.to_dict()
    assert payload["site_name"] == "Local Pulse"
    assert payload["poster"] == detail.poster
    assert payload["event"] == detail.event
    assert payload["performers"] == detail.performers
    assert payload["venue"] == detail.venue
    assert payload["poster_url"] == detail.poster_url
    assert payload["canonical_url"] == "https://example.com/events/one"


def test_create_event_page_context() -> None:
    base = BaseTemplateContext(site_name="Local Pulse")
    detail = _make_event_detail()

    context = create_event_page_context(
        event_detail=detail,
        canonical_url="https://example.com/events/one",
        base=base,
    )

    assert isinstance(context, EventPageContext)
    assert context.canonical_url == "https://example.com/events/one"
