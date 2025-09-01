"""
Context metadata cache aligned with Firestore schema for De Onderbuik v3.

This module provides specialized caching for context metadata and content
following the hybrid context-first architecture defined in the Firestore schema.

Key Features:
- Caching for context_contents (full text)
- Caching for context_metadata (structured data from LangExtract)
- Extraction grounding preservation
- Processing status tracking
- Schema-compliant data structures

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict

import structlog

from ..tier_manager import CacheTierManager
from ..key_generator import get_key_generator
from ..invalidator import CacheInvalidator

logger = structlog.get_logger(__name__)


@dataclass
class ContextContent:
    """
    Represents full context content as per Firestore schema.
    
    Maps to 'context_contents' collection.
    """
    id: str
    content: str  # Full natural language context, no size limit
    created_at: datetime
    updated_at: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to Firestore-compatible dictionary."""
        return {
            "id": self.id,
            "content": self.content,
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }


@dataclass
class ExtractionGrounding:
    """
    Source grounding information from LangExtract.
    """
    source: str  # e.g., "line 3, chars 15-24"
    confidence: float  # 0.0 to 1.0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "source": self.source,
            "confidence": self.confidence
        }


@dataclass
class ContextMetadata:
    """
    Structured metadata extracted by LangExtract plus operational data.
    
    Maps to 'context_metadata' collection in Firestore.
    """
    doc_id: str
    phash: Optional[str] = None  # For image deduplication
    
    # Extracted by LangExtract
    city: Optional[str] = None
    venue_name: Optional[str] = None
    event_date: Optional[str] = None  # ISO format
    artist_names: Optional[List[str]] = None
    price_min: Optional[float] = None
    price_max: Optional[float] = None
    event_type: Optional[str] = None
    
    # Source grounding from LangExtract
    extraction_groundings: Optional[Dict[str, ExtractionGrounding]] = None
    extraction_confidence: Optional[float] = None  # Overall confidence
    
    # Operational metadata
    processing_status: str = "pending"  # pending|enriched|failed
    enrichment_count: int = 0
    source_type: Optional[str] = None  # poster|scrape|manual
    created_at: Optional[datetime] = None
    last_enriched: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to Firestore-compatible dictionary."""
        result = {
            "doc_id": self.doc_id,
            "processing_status": self.processing_status,
            "enrichment_count": self.enrichment_count
        }
        
        # Add optional fields if present
        if self.phash:
            result["phash"] = self.phash
        if self.city:
            result["city"] = self.city
        if self.venue_name:
            result["venue_name"] = self.venue_name
        if self.event_date:
            result["event_date"] = self.event_date
        if self.artist_names:
            result["artist_names"] = self.artist_names
        if self.price_min is not None:
            result["price_min"] = self.price_min
        if self.price_max is not None:
            result["price_max"] = self.price_max
        if self.event_type:
            result["event_type"] = self.event_type
        
        # Add groundings if present
        if self.extraction_groundings:
            result["extraction_groundings"] = {
                field: grounding.to_dict() if isinstance(grounding, ExtractionGrounding) else grounding
                for field, grounding in self.extraction_groundings.items()
            }
        
        if self.extraction_confidence is not None:
            result["extraction_confidence"] = self.extraction_confidence
        
        if self.source_type:
            result["source_type"] = self.source_type
        if self.created_at:
            result["created_at"] = self.created_at
        if self.last_enriched:
            result["last_enriched"] = self.last_enriched
            
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ContextMetadata':
        """Create from Firestore document."""
        # Convert groundings if present
        groundings = None
        if "extraction_groundings" in data:
            groundings = {}
            for field, grounding_data in data["extraction_groundings"].items():
                if isinstance(grounding_data, dict):
                    groundings[field] = ExtractionGrounding(
                        source=grounding_data.get("source", ""),
                        confidence=grounding_data.get("confidence", 0.0)
                    )
        
        return cls(
            doc_id=data["doc_id"],
            phash=data.get("phash"),
            city=data.get("city"),
            venue_name=data.get("venue_name"),
            event_date=data.get("event_date"),
            artist_names=data.get("artist_names"),
            price_min=data.get("price_min"),
            price_max=data.get("price_max"),
            event_type=data.get("event_type"),
            extraction_groundings=groundings,
            extraction_confidence=data.get("extraction_confidence"),
            processing_status=data.get("processing_status", "pending"),
            enrichment_count=data.get("enrichment_count", 0),
            source_type=data.get("source_type"),
            created_at=data.get("created_at"),
            last_enriched=data.get("last_enriched")
        )


class ContextCache:
    """
    Cache for context content and metadata following Firestore schema.
    
    This cache provides efficient access to context data while maintaining
    schema compliance with the Firestore collections.
    """
    
    def __init__(self, cache_manager: Optional[CacheTierManager] = None):
        """
        Initialize context cache.
        
        @param cache_manager: Cache tier manager instance
        @type cache_manager: Optional[CacheTierManager]
        """
        self.cache = cache_manager or CacheTierManager()
        self.key_generator = get_key_generator()
        self.invalidator = CacheInvalidator(self.cache)
        
        # Different TTLs for different data types
        self.content_ttl = 86400 * 7  # 7 days for content
        self.metadata_ttl = 86400  # 24 hours for metadata
        
        self.logger = logger.bind(
            service="context_cache",
            content_ttl_days=self.content_ttl // 86400,
            metadata_ttl_hours=self.metadata_ttl // 3600
        )
    
    async def get_content(self, doc_id: str) -> Optional[ContextContent]:
        """
        Get context content from cache.
        
        @param doc_id: Document ID
        @type doc_id: str
        @return: Context content if cached
        @rtype: Optional[ContextContent]
        """
        try:
            key = self.key_generator.context_key(doc_id)
            cached = await self.cache.get(key)
            
            if cached:
                self.logger.debug(
                    "Context content cache hit",
                    doc_id=doc_id
                )
                return ContextContent(
                    id=cached["id"],
                    content=cached["content"],
                    created_at=cached.get("created_at", datetime.now()),
                    updated_at=cached.get("updated_at", datetime.now())
                )
            
            self.logger.debug(
                "Context content cache miss",
                doc_id=doc_id
            )
            return None
            
        except Exception as e:
            self.logger.error(
                "Failed to get context content from cache",
                doc_id=doc_id,
                error=str(e)
            )
            return None
    
    async def store_content(self, content: ContextContent):
        """
        Store context content in cache.
        
        @param content: Context content to cache
        @type content: ContextContent
        """
        try:
            key = self.key_generator.context_key(content.id)
            
            await self.cache.set(
                key,
                content.to_dict(),
                ttl=self.content_ttl
            )
            
            self.logger.info(
                "Context content cached",
                doc_id=content.id,
                content_length=len(content.content),
                ttl_days=self.content_ttl // 86400
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to cache context content",
                doc_id=content.id,
                error=str(e)
            )
    
    async def get_metadata(self, doc_id: str) -> Optional[ContextMetadata]:
        """
        Get context metadata from cache.
        
        @param doc_id: Document ID
        @type doc_id: str
        @return: Context metadata if cached
        @rtype: Optional[ContextMetadata]
        """
        try:
            # Use a different namespace for metadata
            key = f"v1:metadata:{doc_id}"
            cached = await self.cache.get(key)
            
            if cached:
                self.logger.debug(
                    "Context metadata cache hit",
                    doc_id=doc_id
                )
                return ContextMetadata.from_dict(cached)
            
            self.logger.debug(
                "Context metadata cache miss",
                doc_id=doc_id
            )
            return None
            
        except Exception as e:
            self.logger.error(
                "Failed to get context metadata from cache",
                doc_id=doc_id,
                error=str(e)
            )
            return None
    
    async def store_metadata(self, metadata: ContextMetadata):
        """
        Store context metadata in cache.
        
        @param metadata: Context metadata to cache
        @type metadata: ContextMetadata
        """
        try:
            key = f"v1:metadata:{metadata.doc_id}"
            
            await self.cache.set(
                key,
                metadata.to_dict(),
                ttl=self.metadata_ttl
            )
            
            # Register dependencies if venue or artists are present
            if metadata.venue_name:
                venue_key = self.key_generator.entity_key(metadata.venue_name, "venue")
                await self.invalidator.register_dependency(key, venue_key)
            
            if metadata.artist_names:
                for artist in metadata.artist_names:
                    artist_key = self.key_generator.entity_key(artist, "artist")
                    await self.invalidator.register_dependency(key, artist_key)
            
            self.logger.info(
                "Context metadata cached",
                doc_id=metadata.doc_id,
                city=metadata.city,
                venue=metadata.venue_name,
                processing_status=metadata.processing_status,
                ttl_hours=self.metadata_ttl // 3600
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to cache context metadata",
                doc_id=metadata.doc_id,
                error=str(e)
            )
    
    async def update_processing_status(self, 
                                      doc_id: str, 
                                      status: str,
                                      increment_enrichment: bool = False):
        """
        Update processing status in cached metadata.
        
        @param doc_id: Document ID
        @type doc_id: str
        @param status: New status (pending|enriched|failed)
        @type status: str
        @param increment_enrichment: Whether to increment enrichment count
        @type increment_enrichment: bool
        """
        try:
            metadata = await self.get_metadata(doc_id)
            
            if metadata:
                metadata.processing_status = status
                if increment_enrichment:
                    metadata.enrichment_count += 1
                    metadata.last_enriched = datetime.now()
                
                await self.store_metadata(metadata)
                
                self.logger.info(
                    "Updated processing status",
                    doc_id=doc_id,
                    status=status,
                    enrichment_count=metadata.enrichment_count
                )
            
        except Exception as e:
            self.logger.error(
                "Failed to update processing status",
                doc_id=doc_id,
                status=status,
                error=str(e)
            )
    
    async def invalidate_by_phash(self, phash: str):
        """
        Invalidate all cached data for a given perceptual hash.
        
        @param phash: Perceptual hash
        @type phash: str
        """
        try:
            # This would need to track phash->doc_id mappings
            # For now, we'll use pattern matching
            pattern = f"v1:*:*{phash}*"
            await self.invalidator.invalidate_pattern(pattern)
            
            self.logger.info(
                "Invalidated cache by phash",
                phash=phash
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to invalidate by phash",
                phash=phash,
                error=str(e)
            )
    
    async def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get context cache statistics.
        
        @return: Cache statistics
        @rtype: Dict[str, Any]
        """
        try:
            # Get stats for context and metadata separately
            context_info = await self.invalidator.get_cache_info("v1:contexts:*")
            metadata_info = await self.invalidator.get_cache_info("v1:metadata:*")
            
            return {
                "context_contents": {
                    "total_keys": context_info.get("total_keys", 0),
                    "memory_usage": context_info.get("total_memory", 0),
                    "ttl_days": self.content_ttl // 86400
                },
                "context_metadata": {
                    "total_keys": metadata_info.get("total_keys", 0),
                    "memory_usage": metadata_info.get("total_memory", 0),
                    "ttl_hours": self.metadata_ttl // 3600
                }
            }
            
        except Exception as e:
            self.logger.error(
                "Failed to get context cache stats",
                error=str(e)
            )
            return {"error": str(e)}
    
    async def warm_recent_contexts(self, hours: int = 24) -> int:
        """
        Warm cache with recent contexts (placeholder for actual implementation).
        
        @param hours: Number of hours to look back
        @type hours: int
        @return: Number of contexts warmed
        @rtype: int
        """
        try:
            # This would query Firestore for recent contexts
            # For now, return placeholder
            self.logger.info(
                "Warming recent contexts",
                hours=hours
            )
            
            # Placeholder: In production, this would:
            # 1. Query Firestore for contexts created/updated in last N hours
            # 2. Load them into cache
            # 3. Return count
            
            return 0
            
        except Exception as e:
            self.logger.error(
                "Failed to warm recent contexts",
                hours=hours,
                error=str(e)
            )
            return 0
