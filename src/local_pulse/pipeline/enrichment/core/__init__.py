"""
Core Package - Base Classes and LLM Client

Purpose:
    Contains core infrastructure for enrichment processing:
    - BaseEnrichmentProcessor: Template method pattern for pipeline stages
    - EnrichmentResult: Base result dataclass for all processors
    - LLMClient: Provider-agnostic LLM client protocol

Components:
    - BaseEnrichmentProcessor: Abstract base class for enrichment stages
    - EnrichmentResult: Base result container with success/error handling
    - LLMClient: Provider-agnostic LLM client protocol
    - create_llm_client: Factory for LLM provider instantiation

Design Principles:
    - DRY: Common processor logic centralized in base class
    - OCP: New processors extend base without modification
    - SRP: Each class has single responsibility
    - DIP: Processors depend on repository abstractions
"""

from local_pulse.shared.llm_client import LLMClient
from local_pulse.shared.llm_factory import create_llm_client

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
    "LLMClient",
    "PosterRepositoryProtocol",
    "create_llm_client",
]
