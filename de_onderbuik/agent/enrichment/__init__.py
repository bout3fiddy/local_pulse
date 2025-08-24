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

__all__ = [
    'EnrichmentPlan',
    'EnrichmentStep', 
    'BaseEnrichmentStrategy',
    'StrategyExecutionError',
    'StrategyRegistry',
    'strategy_registry'
]
