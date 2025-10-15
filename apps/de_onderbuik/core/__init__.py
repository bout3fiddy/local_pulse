"""
Core Package - Main Application Services and Interfaces

Purpose:
    Contains core application services, main interfaces, and primary
    business logic coordination.

Components:
    - OpenRouterClient: LLM API client and text generation service
    - TextEnricher: Main text enrichment interface and facade

Design Principles:
    - Primary application interfaces
    - Business logic coordination
    - Clean API facades over complex subsystems
    - Comprehensive error handling
    - Integration point for all services

Usage:
    from apps.de_onderbuik.core import OpenRouterClient
    from apps.de_onderbuik.core.enrich_text import TextEnricher
"""

from .openrouter import OpenRouterClient

__all__ = [
    'OpenRouterClient'
    # TextEnricher imports moved to avoid circular dependencies
]
