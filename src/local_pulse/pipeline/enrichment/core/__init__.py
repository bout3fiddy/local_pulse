"""
Core Package - Base Classes and LLM Client

Purpose:
    Contains core infrastructure for enrichment processing:
    - BaseEnrichmentProcessor: Template method pattern for pipeline stages
    - EnrichmentResult: Base result dataclass for all processors
    - OpenRouterClient: LLM API client for text generation

Components:
    - BaseEnrichmentProcessor: Abstract base class for enrichment stages
    - EnrichmentResult: Base result container with success/error handling
    - OpenRouterClient: LLM API client and text generation service

Design Principles:
    - DRY: Common processor logic centralized in base class
    - OCP: New processors extend base without modification
    - SRP: Each class has single responsibility
    - DIP: Processors depend on repository abstractions

Usage:
    from local_pulse.pipeline.enrichment.core import BaseEnrichmentProcessor, EnrichmentResult
    from local_pulse.integrations.openrouter.client import OpenRouterClient
"""

from local_pulse.integrations.openrouter.client import OpenRouterClient

from .base_processor import (
    BaseEnrichmentProcessor,
    EnrichmentResult,
    EventRepositoryProtocol,
    PosterRepositoryProtocol,
)

__all__ = [
    "BaseEnrichmentProcessor",
    "EnrichmentResult",
    "EventRepositoryProtocol",
    "OpenRouterClient",
    "PosterRepositoryProtocol",
]
