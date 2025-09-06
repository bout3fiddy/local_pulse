"""
Search Models - Shared Data Structures

Purpose:
    Defines common data structures used across search components
    to avoid circular imports and provide consistent interfaces.

Critical Components:
    - SearchIntent: Query intent classification
    - SearchFilters: Structured filter parameters  
    - SearchRequest: Complete search request
    - SearchResult: Individual result with metadata
    - SearchResponse: Complete search response

Navigation Guide:
    1. Enums and basic types (lines 30-60)
    2. Filter models (lines 61-120)
    3. Request/response models (lines 121-200)

Design Decisions:
    - Separate models file to avoid circular imports
    - Dataclasses for clean serialization
    - Type hints for better IDE support
    - Extensible design for future features

Dependencies:
    - Used by: All search components
    - Depends on: Standard library only
    - External: None

Example Usage:
    request = SearchRequest(
        query="jazz concerts",
        filters=SearchFilters(city="Amsterdam"),
        limit=10
    )

Performance Notes:
    - Lightweight dataclasses
    - Fast serialization/deserialization
    - Minimal memory overhead
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json

# ============================================================================
# SEARCH ENUMS
# ============================================================================

class SearchIntent(str, Enum):
    """Search intent classification."""
    DISCOVERY = "discovery"       # Broad exploration
    SPECIFIC = "specific"         # Looking for specific event
    FILTERED = "filtered"         # Heavy filtering criteria
    RECOMMENDATION = "recommendation"  # Personalized suggestions

# ============================================================================
# FILTER MODELS
# ============================================================================

@dataclass
class SearchFilters:
    """Structured search filters."""
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    city: Optional[str] = None
    categories: List[str] = field(default_factory=list)
    price_min: Optional[float] = None
    price_max: Optional[float] = None
    venue: Optional[str] = None
    artists: List[str] = field(default_factory=list)
    capacity_min: Optional[int] = None

    def to_where_clause(self) -> Dict[str, Any]:
        """Convert to ChromaDB where clause."""
        where = {}

        if self.date_from and self.date_to:
            where["date"] = {
                "$gte": self.date_from.isoformat(),
                "$lte": self.date_to.isoformat()
            }
        elif self.date_from:
            where["date"] = {"$gte": self.date_from.isoformat()}
        elif self.date_to:
            where["date"] = {"$lte": self.date_to.isoformat()}

        if self.city:
            where["city"] = self.city

        if self.categories:
            where["category"] = {"$in": self.categories}

        if self.price_min is not None or self.price_max is not None:
            price_filter = {}
            if self.price_min is not None:
                price_filter["$gte"] = self.price_min
            if self.price_max is not None:
                price_filter["$lte"] = self.price_max
            where["price"] = price_filter

        if self.venue:
            where["venue"] = {"$contains": self.venue}

        if self.capacity_min:
            where["capacity"] = {"$gte": self.capacity_min}

        return where

# ============================================================================
# REQUEST/RESPONSE MODELS
# ============================================================================

@dataclass
class SearchRequest:
    """Complete search request."""
    query: Optional[str] = None  # Natural language query
    filters: SearchFilters = field(default_factory=SearchFilters)
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    intent: Optional[SearchIntent] = None
    limit: int = 10
    offset: int = 0
    expand_query: bool = True
    use_cache: bool = True

    def cache_key(self) -> str:
        """Generate cache key for request."""
        key_parts = [
            self.query or "",
            json.dumps(self.filters.__dict__, default=str, sort_keys=True),
            str(self.limit),
            str(self.offset)
        ]
        key_str = "|".join(key_parts)
        return f"search:{hashlib.md5(key_str.encode()).hexdigest()}"

@dataclass
class SearchResult:
    """Single search result with metadata."""
    event_id: str
    title: str
    date: datetime
    venue: str
    price: float

    # Relevance scoring
    relevance_score: float = 0.0
    semantic_score: float = 0.0

    # Additional metadata
    category: Optional[str] = None
    artists: List[str] = field(default_factory=list)
    distance_km: Optional[float] = None

    # Enrichment data
    venue_rating: Optional[float] = None
    tickets_available: Optional[int] = None

    # Explanation
    match_reasons: List[str] = field(default_factory=list)

@dataclass
class SearchResponse:
    """Complete search response."""
    results: List[SearchResult]
    total_count: int
    search_time_ms: float
    cache_hit: bool = False
    query_expansion: Optional[str] = None
    filters_applied: Optional[Dict] = None
