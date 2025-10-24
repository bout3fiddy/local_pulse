"""
Enrichment Module - Production Enrichment System

Purpose:
    Provides enrichment functionality using EnrichmentWithVision for production.
    Uses smart search queries with YAML strategies and LLM consolidation.

Critical Components:
    - EnrichmentWithVision: Main enrichment processor (reads vision from DB)
    - SmartSearchQueryBuilder: YAML strategy-driven query generation
    - EnrichmentConsolidator: LLM-based enrichment validation
    - EventDescriptionEnhancer: Rich event description synthesis

Navigation Guide:
    Production code uses EnrichmentWithVision directly from enrichment_worker.
    This module provides core enrichment utilities.

Design Decisions:
    - Reads pre-computed vision data from database (no re-run)
    - Event-type-specific YAML strategies (music, activism, art, general)
    - LLM validates enrichment quality (filters bad results)
    - Direct provider calls (Spotify, Google CSE, Google Places)

Dependencies:
    - Used by: enrichment_worker (production), testing scripts
    - Depends on: extractors (Spotify, Google CSE, Google Places), core (OpenRouter)
    - External: Spotify API, Google Custom Search API, Google Places API

Example Usage:
    from apps.de_onderbuik.enrichment.enrichment_with_vision import EnrichmentWithVision
    
    enricher = EnrichmentWithVision(db_pool)
    success, data, error = await enricher.enrich_poster(poster_id)
"""

import logging

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# EXPORTS - Public API
# ============================================================================

__all__ = [
    # Production enrichment (three-stage pipeline)
    'EnrichmentWithVision',
    'SmartSearchQueryBuilder',
    'EnrichmentConsolidator',
    'EventDescriptionEnhancer',
    'StrategyLoader',
]
