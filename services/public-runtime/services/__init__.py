"""
Frontend Services - Business logic layer.

Pure functions for slug generation and data serialization.
"""

from local_pulse.public_runtime.services.serialization_service import (
    entity_to_dict,
    event_summary_to_dict,
    serialize_event_detail,
    venue_to_dict,
)
from local_pulse.public_runtime.services.slug_service import create_slug, parse_event_slug

__all__ = [
    # Serialization service
    "entity_to_dict",
    "event_summary_to_dict",
    "serialize_event_detail",
    "venue_to_dict",
    # Slug service
    "create_slug",
    "parse_event_slug",
]
