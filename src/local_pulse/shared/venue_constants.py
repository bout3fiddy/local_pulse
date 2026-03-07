"""Venue / Google Places constants used across domains.

Shared by pipeline venue resolution, integrations/google_places,
and frontend venue autocomplete.
"""

# Google Places API defaults
GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS = 15.0
GOOGLE_PLACES_DEFAULT_MAX_RESULTS = 20
GOOGLE_PLACES_API_MAX_RESULTS = 20

# Venue autocomplete UX
VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH = 3
VENUE_AUTOCOMPLETE_MAX_RESULTS = 6
