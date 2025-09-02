"""
Enrichment worker components for background context enhancement.

This package provides the enrichment pipeline components for progressively
enhancing contexts with additional information from external sources.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from .entity_extractor import EntityExtractor, Entity, EntityValidator
from .tavily_enricher import TavilyEnricher
from .synthesizer import EnrichmentSynthesizer, QualityValidator, ValidationResult
from .progressive_enhancer import ProgressiveEnhancer, EnhancementResult
from .worker import EnrichmentWorker

__all__ = [
    "EntityExtractor",
    "Entity",
    "EntityValidator",
    "TavilyEnricher",
    "EnrichmentSynthesizer",
    "QualityValidator",
    "ValidationResult",
    "ProgressiveEnhancer",
    "EnhancementResult",
    "EnrichmentWorker",
]
