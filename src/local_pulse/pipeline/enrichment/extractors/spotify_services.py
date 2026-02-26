"""Backward-compatible exports for Spotify service components."""

from __future__ import annotations

import sentry_sdk

from local_pulse.pipeline.enrichment.extractors.spotify_service_client import SpotifyClient
from local_pulse.pipeline.enrichment.extractors.spotify_service_models import (
    SpotifyAlbumsResponsePayload,
    SpotifyArtistPayload,
    SpotifyArtistsPagePayload,
    SpotifyArtistsResponsePayload,
    SpotifyFollowersPayload,
    SpotifySearchResponsePayload,
    SpotifyTracksResponsePayload,
    TModel,
)
from local_pulse.pipeline.enrichment.extractors.spotify_service_profile import SpotifyProfileScorer
from local_pulse.pipeline.enrichment.extractors.spotify_service_query import SpotifyQueryService
from local_pulse.pipeline.enrichment.extractors.spotify_service_suggestions import (
    SpotifyVenueSuggestions,
)

__all__ = [
    "TModel",
    "SpotifyAlbumsResponsePayload",
    "SpotifyArtistPayload",
    "SpotifyArtistsPagePayload",
    "SpotifyArtistsResponsePayload",
    "SpotifyClient",
    "SpotifyFollowersPayload",
    "SpotifyProfileScorer",
    "SpotifyQueryService",
    "SpotifySearchResponsePayload",
    "SpotifyTracksResponsePayload",
    "SpotifyVenueSuggestions",
    "sentry_sdk",
]
