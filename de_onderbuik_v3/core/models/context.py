"""
ContextDocument model for vector storage

This module defines the ContextDocument model used for storing and retrieving
context information in the vector database, following Phase 1 specifications.

Key Features:
- 768-dimensional embedding vectors
- Content deduplication via SHA256 hashing
- Source tracking for data lineage
- Enrichment iteration tracking
- Automatic validation and normalization

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import hashlib
from datetime import datetime
from enum import Enum
from typing import List, Optional
import numpy as np

from pydantic import Field, field_validator, model_validator

from .base import IdentifiedModel


class SourceType(str, Enum):
    """Enumeration of possible context sources."""
    POSTER = "poster"
    SCRAPE = "scrape"
    MANUAL = "manual"
    ENRICHMENT = "enrichment"


class ContextDocument(IdentifiedModel):
    """
    Core model for storing context information in vector database.
    
    This model represents a piece of context that will be embedded and stored
    in Pinecone for semantic search. It includes validation to ensure data
    quality and consistency.
    
    Attributes:
        content: The actual text content (50-10000 chars)
        content_hash: SHA256 hash for deduplication
        embeddings: 768-dimensional normalized vector
        enrichment_count: Number of enrichment iterations
        source_type: Origin of the context
        source_refs: List of source references for lineage
    """
    
    content: str = Field(
        ...,
        min_length=50,
        max_length=10000,
        description="The text content to be embedded and stored"
    )
    
    content_hash: Optional[str] = Field(
        default=None,
        description="SHA256 hash of content for deduplication"
    )
    
    embeddings: List[float] = Field(
        ...,
        description="768-dimensional embedding vector"
    )
    
    enrichment_count: int = Field(
        default=0,
        ge=0,
        description="Number of times this context has been enriched"
    )
    
    source_type: SourceType = Field(
        ...,
        description="The origin type of this context"
    )
    
    source_refs: List[str] = Field(
        default_factory=list,
        description="References to source data for lineage tracking"
    )
    
    @field_validator("content")
    @classmethod
    def validate_content_meaningful(cls, v):
        """
        Ensure content is meaningful and not just whitespace.
        
        @param v: The content value to validate
        @return: The validated content (stripped)
        @raises: ValueError if content is not meaningful
        """
        stripped = v.strip()
        if not stripped or len(stripped) < 50:
            raise ValueError(
                f"Content must be at least 50 characters after stripping whitespace, got {len(stripped)}"
            )
        return stripped
    
    @field_validator("embeddings")
    @classmethod
    def validate_embeddings(cls, v):
        """
        Validate embedding dimensions and normalization.
        
        @param v: The embeddings list to validate
        @return: The validated embeddings
        @raises: ValueError if embeddings are invalid
        """
        if len(v) != 768:
            raise ValueError(f"Embeddings must have exactly 768 dimensions, got {len(v)}")
        
        # Check if embeddings are normalized (L2 norm should be ~1)
        norm = np.linalg.norm(v)
        if abs(norm - 1.0) > 0.01:  # Allow small tolerance
            raise ValueError(
                f"Embeddings must be L2 normalized (norm should be ~1.0), got {norm:.4f}"
            )
        
        return v
    
    @model_validator(mode="after")
    def compute_content_hash(self):
        """
        Auto-compute content hash if not provided.
        
        @return: The model with computed content hash
        """
        if self.content_hash is None and self.content:
            self.content_hash = hashlib.sha256(self.content.encode()).hexdigest()
        return self
    
    @field_validator("source_refs")
    @classmethod
    def validate_source_refs(cls, v):
        """
        Ensure source references are non-empty strings.
        
        @param v: The source_refs list to validate
        @return: The validated source_refs
        @raises: ValueError if any reference is empty
        """
        for ref in v:
            if not ref or not ref.strip():
                raise ValueError("Source references must be non-empty strings")
        return v
    
    def to_pinecone_format(self) -> dict:
        """
        Convert to Pinecone upsert format.
        
        @return: Dictionary formatted for Pinecone upsert
        @rtype: dict
        """
        return {
            "id": self.id,
            "values": self.embeddings,
            "metadata": {
                "content_preview": self.content[:1000],  # First 1000 chars for preview
                "created_at": int(self.created_at.timestamp()),
                "doc_type": self.source_type if isinstance(self.source_type, str) else self.source_type.value,
                "enrichment_count": self.enrichment_count,
                "content_hash": self.content_hash,
            }
        }
    
    def increment_enrichment(self) -> None:
        """
        Increment the enrichment count and update timestamp.
        
        This method should be called each time the context is enriched
        with additional information.
        """
        self.enrichment_count += 1
        self.update_timestamp()
    
    def add_source_ref(self, ref: str) -> None:
        """
        Add a new source reference to the lineage.
        
        @param ref: The source reference to add
        """
        if ref and ref not in self.source_refs:
            self.source_refs.append(ref)
            self.update_timestamp()
    
    model_config = {
        "use_enum_values": True,
        "json_encoders": {
            datetime: lambda v: v.isoformat() + "Z"
        }
    }
