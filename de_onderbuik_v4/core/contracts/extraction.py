# core/contracts/extraction.py

"""
Content extraction contracts - structured data from unstructured input.
"""

from abc import ABC, abstractmethod
from typing import Union, List, Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

class ExtractionMode(Enum):
    """Extraction mode determines processing strategy."""
    POSTER_VISION = "poster_vision"    # Image processing
    TEXT_SEMANTIC = "text_semantic"    # Text processing
    CHAT_CONTEXT = "chat_context"      # Conversational enrichment

class ExtractionStatus(Enum):
    """Extraction operation status."""
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial"        # Some data extracted
    FAILED = "failed"
    MODEL_UNAVAILABLE = "model_down"   # Fallback needed

@dataclass
class ExtractionResult:
    """Structured extraction result."""
    # Core event data
    event_name: Optional[str] = None
    venue_name: Optional[str] = None
    date: Optional[str] = None  # ISO format
    time: Optional[str] = None  # HH:MM format
    description: Optional[str] = None

    # Semantic data
    narrative: Optional[str] = None      # For Pinecone
    embeddings: Optional[List[float]] = None

    # Structured data
    event_data: Dict[str, Any] = None    # Event data dictionary
    metadata: Dict[str, Any] = None      # For Firestore
    search_filters: Dict[str, Any] = None
    
    # Additional properties
    semantic_query: Optional[str] = None  # For search
    source_grounding: Optional[Dict] = None  # Source map
    estimated_cost_usd: float = 0.0

    # Optional provider search strings generated from extraction
    # Structure:
    #   {
    #     "entity": {"primary": str, "alternates": list[str]},
    #     "venue": {"primary": str, "alternates": list[str]},
    #     "event": {"primary": str, "alternates": list[str]},
    #   }
    search_strings: Optional[Dict[str, Dict[str, Any]]] = None

    # Operation metadata
    status: ExtractionStatus = ExtractionStatus.FAILED
    confidence: float = 0.0
    processing_time_ms: float = 0.0
    model_used: Optional[str] = None
    fallback_used: bool = False

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}
        if self.search_filters is None:
            self.search_filters = {}
        if self.event_data is None:
            self.event_data = {}
        if self.search_strings is None:
            self.search_strings = {}

class ContentExtractor(ABC):
    """Abstract content extractor contract."""

    @abstractmethod
    async def extract(
        self,
        content: Union[str, bytes],
        mode: ExtractionMode,
        correlation_id: str = ""
    ) -> ExtractionResult:
        """
        Extract structured data with fallback handling.

        MUST handle model failures gracefully.
        MUST return partial results when possible.
        MUST normalize all text to English.
        """
        pass

    @abstractmethod
    async def health_check(self) -> Dict[str, str]:
        """Check health of extraction models."""
        pass
