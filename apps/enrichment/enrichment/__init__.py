"""
Enrichment Module - Production Enrichment System

Purpose:
    Provides enrichment functionality using LLM consolidation.

Critical Components:
    - EnrichmentConsolidator: LLM-based enrichment validation (DEPRECATED - kept for backwards compatibility)

Navigation Guide:
    Production code uses PreEnrichmentProcessor and DeepEnrichmentProcessor.
    This module provides core enrichment utilities.

Design Decisions:
    - Reads pre-computed vision data from database (no re-run)
    - Spotify and Google Places enrichment go directly to context_document
    - Compiler handles all LLM-based synthesis from context_document

Dependencies:
    - Used by: enrichment_worker (production), testing scripts
    - Depends on: extractors (Spotify, Google Places), core (OpenRouter)
    - External: Spotify API, Google Places API
"""

import logging

from apps.enrichment.enrichment.consolidator import EnrichmentConsolidator
from apps.enrichment.enrichment.response_parser import (
    ResponseParseError,
    ResponseParser,
)

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# EXPORTS - Public API
# ============================================================================

__all__ = [
    # Core components
    "EnrichmentConsolidator",
    # Response parsing utilities
    "ResponseParser",
    "ResponseParseError",
]
