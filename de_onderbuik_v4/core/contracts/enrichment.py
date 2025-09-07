# core/contracts/enrichment.py

"""
Enrichment contracts - dual-path cost-optimized enhancement.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from enum import Enum

class EnrichmentSource(Enum):
    """Enrichment data sources by cost."""
    CACHE = "cache"              # $0
    GOOGLE_KG = "google_kg"      # $0 (free tier)
    GOOGLE_PLACES = "google_places"  # $0.017/request
    TAVILY = "tavily"            # $0.008/credit

    @property
    def cost_usd(self) -> float:
        """Cost per request."""
        costs = {
            self.CACHE: 0.0,
            self.GOOGLE_KG: 0.0,
            self.GOOGLE_PLACES: 0.017,
            self.TAVILY: 0.008
        }
        return costs[self]

@dataclass
class EnrichmentRequest:
    """Request for entity enrichment."""
    entity_name: str
    entity_type: str  # "venue", "entity", "genre"
    context: Optional[str] = None  # Additional context
    max_cost_usd: float = 0.05  # Cost limit
    required_fields: List[str] = field(default_factory=list)
    correlation_id: str = ""

@dataclass
class EnrichmentResult:
    """Enriched entity data."""
    entity_name: str
    entity_type: str
    enriched_data: Dict[str, Any]
    source: EnrichmentSource
    confidence: float
    cost_usd: float
    processing_time_ms: float
    cached: bool = False
    fallback_used: bool = False

    def __post_init__(self):
        if not 0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be 0-1, got {self.confidence}")

class EnrichmentService(ABC):
    """Abstract enrichment service with cost optimization."""

    @abstractmethod
    async def enrich(
        self,
        request: EnrichmentRequest
    ) -> EnrichmentResult:
        """
        Enrich entity with tiered approach.

        MUST try free sources first (cache, Google KG).
        MUST respect max_cost_usd limit.
        MUST cache results for reuse.
        MUST track costs accurately.
        """
        pass

    @abstractmethod
    async def batch_enrich(
        self,
        requests: List[EnrichmentRequest]
    ) -> List[EnrichmentResult]:
        """
        Batch enrichment for efficiency.

        MUST deduplicate requests.
        MUST use batch APIs where available.
        MUST process in parallel where possible.
        """
        pass

    @abstractmethod
    async def get_cost_report(
        self,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Get enrichment cost report.

        Returns: Costs by source, cache hit rates, savings.
        """
        pass
