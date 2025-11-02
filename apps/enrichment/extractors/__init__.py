"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains external API extractors used by EnrichmentWithVision.
    Each extractor provides a clean interface to a specific external service.

Components:
    - GoogleCustomSearchExtractor: Google CSE + Gemini for social media
    - GooglePlacesExtractor: Google Places API for venue information
    - SpotifyExtractor: Spotify API for music and artist data
    - SoundCloudExtractor: SoundCloud API for music and artist data
    - MusicExtractor: Unified wrapper for Spotify and SoundCloud with fallback

Design Principles:
    - Single responsibility: One extractor per API service
    - Consistent interfaces across all extractors
    - Robust error handling and retry logic
    - Cost tracking and rate limiting
    - Comprehensive logging for debugging

Usage:
    from apps.enrichment.extractors import MusicExtractor, GooglePlacesExtractor
"""

from .google_custom_search_extractor import GoogleCustomSearchExtractor
from .google_places_extractor import GooglePlacesExtractor
from .spotify_extractor import SpotifyExtractor
from .soundcloud_extractor import SoundCloudExtractor
from .music_extractor import MusicExtractor

__all__ = [
    'GoogleCustomSearchExtractor',
    'GooglePlacesExtractor',
    'SpotifyExtractor',
    'SoundCloudExtractor',
    'MusicExtractor',
]
