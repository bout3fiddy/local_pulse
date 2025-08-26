"""
Enrichment system for the plan-and-execute architecture.

This package contains the new enrichment system that replaces the hardcoded
specialized agents with a flexible plan-and-execute approach.
"""

from .strategies import (
    EnrichmentPlan, 
    EnrichmentStep, 
    BaseEnrichmentStrategy, 
    StrategyExecutionError,
    StrategyRegistry,
    strategy_registry
)

from .web_enrichment_strategy import WebEnrichmentStrategy
from .providers import TavilySearchProvider, SerpApiSearchProvider

# Backwards compatibility
TavilySearchStrategy = WebEnrichmentStrategy

__all__ = [
    'EnrichmentPlan',
    'EnrichmentStep', 
    'BaseEnrichmentStrategy',
    'StrategyExecutionError',
    'StrategyRegistry',
    'strategy_registry',
    'WebEnrichmentStrategy',
    'TavilySearchProvider',
    'SerpApiSearchProvider',
    'TavilySearchStrategy'  # Deprecated
]
