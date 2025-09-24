"""
Extractors Package - API-based Data Extraction Services

Purpose:
    Contains all external API extractors for gathering data from various sources.
    Each extractor provides a clean interface to a specific external service.

Components:
    - GoogleKGExtractor: Google Knowledge Graph API integration
    - GooglePlacesExtractor: Google Places API for venue information  
    - SpotifyExtractor: Spotify API for music and artist data
    - TavilyExtractor: Tavily API for web search and content
    - QRExtractor: QR code extraction from images using OpenCV and LLM vision

Design Principles:
    - Single responsibility: One extractor per API service
    - Consistent interfaces across all extractors
    - Robust error handling and retry logic
    - Cost tracking and rate limiting
    - Comprehensive logging for debugging

Usage:
    from de_onderbuik.extractors import GoogleKGExtractor, SpotifyExtractor, QRExtractor
"""

from .google_kg_extractor import GoogleKGExtractor
from .google_places_extractor import GooglePlacesExtractor  
from .qr_extractor import QRExtractor
from .spotify_extractor import SpotifyExtractor
from .tavily_extractor import TavilyExtractor

__all__ = [
    'GoogleKGExtractor',
    'GooglePlacesExtractor',
    'QRExtractor', 
    'SpotifyExtractor',
    'TavilyExtractor'
]
