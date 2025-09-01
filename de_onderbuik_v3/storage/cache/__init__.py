"""
Comprehensive caching system for De Onderbuik v3.

This package provides a production-hardened multi-tier caching system with
distributed coordination, intelligent invalidation, and comprehensive monitoring
as specified in Phase 6 caching requirements.

Key Components:
- Multi-tier cache manager (L1/L2/L3)
- SHA256-based key generation
- SCAN-based cache invalidation (production-safe)
- Specialized caches for different data types
- Distributed cache warming with coordination
- Comprehensive monitoring and analytics

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

# Core caching components
from .tier_manager import CacheTierManager, DistributedCacheStatistics
from .key_generator import CacheKeyGenerator, get_key_generator
from .invalidator import CacheInvalidator

# Specialized caches
from .specialized import (
    EmbeddingCache,
    SearchResultCache,
    ResponseCache,
    EntityCache,
    # Schema-compliant caches
    ContextCache,
    ContextContent,
    ContextMetadata,
    ExtractionGrounding,
    SessionCache,
    SessionData,
    UserProfile,
    JobCache,
    EnrichmentJob,
    CostLog,
    JobStatus
)

# Cache warming
from .warming import (
    CacheWarmer,
    DistributedLockManager,
    WarmingScheduler
)

# Monitoring
from .monitoring import (
    CacheMonitor,
    MetricsStore,
    PrometheusExporter
)

# Legacy compatibility
from .entity_cache import EntityCache as LegacyEntityCache, CachedEnrichment, CacheStatistics

__all__ = [
    # Core components
    "CacheTierManager",
    "DistributedCacheStatistics",
    "CacheKeyGenerator", 
    "get_key_generator",
    "CacheInvalidator",
    
    # Specialized caches
    "EmbeddingCache",
    "SearchResultCache", 
    "ResponseCache",
    "EntityCache",
    
    # Schema-compliant caches
    "ContextCache",
    "ContextContent",
    "ContextMetadata",
    "ExtractionGrounding",
    "SessionCache",
    "SessionData",
    "UserProfile",
    "JobCache",
    "EnrichmentJob",
    "CostLog",
    "JobStatus",
    
    # Cache warming
    "CacheWarmer",
    "DistributedLockManager",
    "WarmingScheduler",
    
    # Monitoring
    "CacheMonitor",
    "MetricsStore",
    "PrometheusExporter",
    
    # Legacy compatibility
    "LegacyEntityCache",
    "CachedEnrichment",
    "CacheStatistics",
]
