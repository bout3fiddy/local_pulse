"""
Core data models for De Onderbuik v3

This package provides the core data models used throughout the application,
including context documents, metadata documents, and search filters.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from .base import IdentifiedModel, TimestampedModel
from .context import ContextDocument, SourceType
from .filters import SearchFilterModel
from .metadata import EventType, MetadataDocument

__all__ = [
    # Base models
    "TimestampedModel",
    "IdentifiedModel",
    # Context models
    "ContextDocument",
    "SourceType",
    # Metadata models
    "MetadataDocument",
    "EventType",
    # Filter models
    "SearchFilterModel",
]
