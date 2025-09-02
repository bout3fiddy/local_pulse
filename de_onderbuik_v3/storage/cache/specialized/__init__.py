"""
Specialized cache implementations for De Onderbuik v3.

This package provides purpose-built caches for specific data types with
appropriate invalidation strategies and optimizations, all aligned with
the Firestore schema definitions.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from .embedding_cache import EmbeddingCache
from .search_cache import SearchResultCache
from .response_cache import ResponseCache
from .entity_cache import EntityCache

# Schema-compliant caches for Firestore collections
from .context_cache import (
    ContextCache,
    ContextContent,
    ContextMetadata,
    ExtractionGrounding
)
from .session_cache import (
    SessionCache,
    SessionData,
    UserProfile
)
from .job_cache import (
    JobCache,
    EnrichmentJob,
    CostLog,
    JobStatus
)

__all__ = [
    # Original specialized caches
    "EmbeddingCache",
    "SearchResultCache", 
    "ResponseCache",
    "EntityCache",
    
    # Context caching (Firestore schema compliant)
    "ContextCache",
    "ContextContent",
    "ContextMetadata",
    "ExtractionGrounding",
    
    # Session and user caching
    "SessionCache",
    "SessionData",
    "UserProfile",
    
    # Job and cost tracking
    "JobCache",
    "EnrichmentJob",
    "CostLog",
    "JobStatus",
]
