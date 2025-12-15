"""
Enrichment Module - Production Enrichment System

Purpose:
    Provides enrichment functionality using LLM consolidation.

Critical Components:
    - EnrichmentConsolidator: LLM-based enrichment validation
    - EventDescriptionEnhancer: Rich event description synthesis

Navigation Guide:
    Production code uses PreEnrichmentProcessor and DeepEnrichmentProcessor.
    This module provides core enrichment utilities.

Design Decisions:
    - Reads pre-computed vision data from database (no re-run)
    - LLM validates enrichment quality (filters bad results)
    - Direct provider calls (Spotify, Exa, Google Places)

Dependencies:
    - Used by: enrichment_worker (production), testing scripts
    - Depends on: extractors (Spotify, Exa, Google Places), core (OpenRouter)
    - External: Spotify API, Exa API, Google Places API
"""

import logging

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# EXPORTS - Public API
# ============================================================================

__all__ = [
    # Production enrichment utilities
    'EnrichmentConsolidator',
    'EventDescriptionEnhancer',
]
