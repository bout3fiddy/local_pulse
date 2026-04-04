"""
Core Package - Base Classes for Enrichment Processing.

Purpose:
    Contains core infrastructure for enrichment processing:
    - BaseEnrichmentProcessor: Template method pattern for pipeline stages

Design Principles:
    - DRY: Common processor logic centralized in base class
    - OCP: New processors extend base without modification
    - SRP: Each class has single responsibility
    - DIP: Processors depend on repository abstractions
"""

from .base_processor import (
    BaseEnrichmentProcessor,
    EventRepositoryProtocol,
    PosterRepositoryProtocol,
)

__all__ = [
    "BaseEnrichmentProcessor",
    "EventRepositoryProtocol",
    "PosterRepositoryProtocol",
]
