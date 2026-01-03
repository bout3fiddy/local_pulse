"""
Frontend Services - Business logic layer.

Pure functions for event processing, slug generation, city extraction,
and data serialization. These can be tested independently of the web framework.
"""

from apps.frontend.services.city_service import city_to_color, extract_city_from_google_places
from apps.frontend.services.date_service import (
    contains_date_info,
    contains_time_info,
    separate_schedule_strings,
)
from apps.frontend.services.event_service import (
    ActiveFilters,
    EventTiming,
    build_active_filters,
    classify_event_timing,
    count_events_by_timing,
    filter_events_by_timing,
    get_week_bounds,
    matches_date_bucket,
    sort_events_by_recency,
)
from apps.frontend.services.serialization_service import (
    entity_to_dict,
    event_summary_to_dict,
    serialize_event_detail,
    venue_to_dict,
)
from apps.frontend.services.slug_service import compute_resolved_slugs, create_slug
from apps.frontend.services.view_models import (
    BaseTemplateContext,
    EventPageContext,
    LandingPageContext,
    create_base_context,
    create_event_page_context,
    create_landing_page_context,
)

__all__ = [
    # City service
    "extract_city_from_google_places",
    "city_to_color",
    # Date service
    "contains_date_info",
    "contains_time_info",
    "separate_schedule_strings",
    # Event service
    "sort_events_by_recency",
    "build_active_filters",
    "classify_event_timing",
    "filter_events_by_timing",
    "count_events_by_timing",
    "matches_date_bucket",
    "get_week_bounds",
    "EventTiming",
    "ActiveFilters",
    # Serialization service
    "entity_to_dict",
    "event_summary_to_dict",
    "serialize_event_detail",
    "venue_to_dict",
    # Slug service
    "create_slug",
    "compute_resolved_slugs",
    # View models
    "BaseTemplateContext",
    "LandingPageContext",
    "EventPageContext",
    "create_base_context",
    "create_landing_page_context",
    "create_event_page_context",
]
