"""
View Models - Template context preparation.

Dataclasses that encapsulate template context building, separating
view logic from route handlers. Each view model contains all data
needed to render a specific template.
"""

import logging
from dataclasses import dataclass
from typing import Optional

from apps.frontend.models import (
    Entity,
    Event,
    EventDetail,
    EventSummary,
    FilterOptions,
    Poster,
    VisionContext,
)
from apps.frontend.services.event_service import ActiveFilters

logger = logging.getLogger(__name__)

__all__ = [
    "BaseTemplateContext",
    "LandingPageContext",
    "EventPageContext",
    "create_landing_page_context",
    "create_event_page_context",
]


@dataclass
class BaseTemplateContext:
    """
    Common template context shared across all pages.

    Contains site-wide configuration and authentication details
    that are needed by the base template layout.

    @type site_name: str
    @ivar site_name: Application name for title/branding

    @type site_url: str
    @ivar site_url: Base URL of the site

    @type ingestion_api_url: str
    @ivar ingestion_api_url: URL for the ingestion API

    @type supabase_url: str
    @ivar supabase_url: Supabase project URL

    @type supabase_anon_key: str
    @ivar supabase_anon_key: Supabase anonymous key for client-side auth

    @type google_places_api_key: str
    @ivar google_places_api_key: Google Places API key for maps
    """

    site_name: str
    site_url: str = ""
    ingestion_api_url: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    google_places_api_key: str = ""

    def to_dict(self) -> dict:
        """Convert to dictionary for template context."""
        return {
            "site_name": self.site_name,
            "site_url": self.site_url,
            "ingestion_api_url": self.ingestion_api_url,
            "supabase_url": self.supabase_url,
            "supabase_anon_key": self.supabase_anon_key,
            "google_places_api_key": self.google_places_api_key,
        }


@dataclass
class LandingPageContext:
    """
    Template context for the landing page.

    Contains all data needed to render the event listing page,
    including events, filters, and resolved slugs.

    @type events: list[EventSummary]
    @ivar events: List of events to display

    @type resolved_slugs: dict[str, str]
    @ivar resolved_slugs: Mapping of poster_id to collision-resolved slug

    @type filter_options: FilterOptions
    @ivar filter_options: Available filter options (cities, genres, etc.)

    @type active_filters: dict[str, Optional[str]]
    @ivar active_filters: Currently active filter values

    @type has_active_filters: bool
    @ivar has_active_filters: Whether any filter is active

    @type base: BaseTemplateContext
    @ivar base: Common template context
    """

    events: list[EventSummary]
    resolved_slugs: dict[str, str]
    filter_options: FilterOptions
    active_filters: dict[str, Optional[str]]
    has_active_filters: bool
    base: BaseTemplateContext

    def to_dict(self) -> dict:
        """Convert to dictionary for template context."""
        context = self.base.to_dict()
        context.update(
            {
                "events": self.events,
                "resolved_slugs": self.resolved_slugs,
                "filter_options": self.filter_options,
                "active_filters": self.active_filters,
                "has_active_filters": self.has_active_filters,
            }
        )
        return context


@dataclass
class EventPageContext:
    """
    Template context for individual event pages.

    Contains all data needed to render an event detail page,
    including event info, performers, venue, and metadata.

    @type poster: Poster
    @ivar poster: Poster information

    @type event: Event
    @ivar event: Event details

    @type performers: list[Entity]
    @ivar performers: List of performers

    @type venue: Optional[Entity]
    @ivar venue: Venue entity if available

    @type poster_url: str
    @ivar poster_url: URL to the poster image

    @type vision_context: Optional[VisionContext]
    @ivar vision_context: Vision analysis context

    @type canonical_url: str
    @ivar canonical_url: Canonical URL for SEO

    @type base: BaseTemplateContext
    @ivar base: Common template context
    """

    poster: Poster
    event: Event
    performers: list[Entity]
    venue: Optional[Entity]
    poster_url: str
    vision_context: Optional[VisionContext]
    canonical_url: str
    base: BaseTemplateContext

    def to_dict(self) -> dict:
        """Convert to dictionary for template context."""
        context = self.base.to_dict()
        context.update(
            {
                "poster": self.poster,
                "event": self.event,
                "performers": self.performers,
                "venue": self.venue,
                "poster_url": self.poster_url,
                "vision_context": self.vision_context,
                "canonical_url": self.canonical_url,
            }
        )
        return context

    @classmethod
    def from_event_detail(
        cls,
        event_detail: EventDetail,
        canonical_url: str,
        base: BaseTemplateContext,
    ) -> "EventPageContext":
        """
        Create EventPageContext from an EventDetail object.

        @type event_detail: EventDetail
        @param event_detail: Event detail from database

        @type canonical_url: str
        @param canonical_url: Canonical URL for SEO

        @type base: BaseTemplateContext
        @param base: Common template context

        @rtype: EventPageContext
        @return: Context ready for template rendering
        """
        return cls(
            poster=event_detail.poster,
            event=event_detail.event,
            performers=event_detail.performers,
            venue=event_detail.venue,
            poster_url=event_detail.poster_url,
            vision_context=event_detail.vision_context,
            canonical_url=canonical_url,
            base=base,
        )


def create_base_context(
    site_name: str,
    site_url: str = "",
    ingestion_api_url: str = "",
    supabase_url: str = "",
    supabase_anon_key: str = "",
    google_places_api_key: str = "",
) -> BaseTemplateContext:
    """
    Create base template context from settings.

    @type site_name: str
    @param site_name: Application name

    @type site_url: str
    @param site_url: Base URL of the site

    @type ingestion_api_url: str
    @param ingestion_api_url: URL for the ingestion API

    @type supabase_url: str
    @param supabase_url: Supabase project URL

    @type supabase_anon_key: str
    @param supabase_anon_key: Supabase anonymous key

    @type google_places_api_key: str
    @param google_places_api_key: Google Places API key

    @rtype: BaseTemplateContext
    @return: Base context for templates
    """
    return BaseTemplateContext(
        site_name=site_name,
        site_url=site_url,
        ingestion_api_url=ingestion_api_url,
        supabase_url=supabase_url,
        supabase_anon_key=supabase_anon_key,
        google_places_api_key=google_places_api_key,
    )


def create_landing_page_context(
    events: list[EventSummary],
    resolved_slugs: dict[str, str],
    filter_options: FilterOptions,
    active_filters: ActiveFilters,
    base: BaseTemplateContext,
) -> LandingPageContext:
    """
    Create landing page context from event data.

    @type events: list[EventSummary]
    @param events: List of events to display

    @type resolved_slugs: dict[str, str]
    @param resolved_slugs: Mapping of poster_id to slug

    @type filter_options: FilterOptions
    @param filter_options: Available filter options

    @type active_filters: ActiveFilters
    @param active_filters: Currently active filters

    @type base: BaseTemplateContext
    @param base: Common template context

    @rtype: LandingPageContext
    @return: Context ready for template rendering
    """
    return LandingPageContext(
        events=events,
        resolved_slugs=resolved_slugs,
        filter_options=filter_options,
        active_filters=active_filters.filters,
        has_active_filters=active_filters.has_active,
        base=base,
    )


def create_event_page_context(
    event_detail: EventDetail,
    canonical_url: str,
    base: BaseTemplateContext,
) -> EventPageContext:
    """
    Create event page context from event detail.

    @type event_detail: EventDetail
    @param event_detail: Event detail from database

    @type canonical_url: str
    @param canonical_url: Canonical URL for SEO

    @type base: BaseTemplateContext
    @param base: Common template context

    @rtype: EventPageContext
    @return: Context ready for template rendering
    """
    return EventPageContext.from_event_detail(
        event_detail=event_detail,
        canonical_url=canonical_url,
        base=base,
    )
