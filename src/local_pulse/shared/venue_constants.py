"""Venue autocomplete and entity type label constants."""

from local_pulse.shared.entity_types import PERFORMER_ENTITY_TYPE_LABELS, VENUE_ENTITY_TYPE_LABELS

VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH = 3  # Minimum chars before querying providers
VENUE_AUTOCOMPLETE_MAX_RESULTS = 6  # Max suggestions returned for autocomplete
DEFAULT_VENUE_CONFIDENCE = 0.95
VENUE_ENTITY_TYPES = VENUE_ENTITY_TYPE_LABELS
PERFORMER_ENTITY_TYPES = PERFORMER_ENTITY_TYPE_LABELS
