"""
Search filter models for hybrid queries

This module defines filter models used for searching and querying
both vector and document stores, following Phase 1 specifications.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class SearchFilterModel(BaseModel):
    """
    Filter model for hybrid search operations.
    
    This model defines the parameters that can be used to filter
    search results from both vector and document stores, enabling
    precise querying alongside semantic search.
    
    Attributes:
        city: Exact match filter for city
        venue_name: Exact match filter for venue
        event_date_from: Start of date range (inclusive)
        event_date_to: End of date range (inclusive)
        artist_names_contains: Match any of the specified artists
        min_confidence: Minimum extraction confidence threshold
        source_type: Filter by context source type
        max_results: Maximum number of results to return
    """
    
    # Location filters
    city: Optional[str] = Field(
        default=None,
        description="Filter by exact city match"
    )
    
    venue_name: Optional[str] = Field(
        default=None,
        description="Filter by exact venue name match"
    )
    
    # Date range filters
    event_date_from: Optional[datetime] = Field(
        default=None,
        description="Filter events from this date (inclusive)"
    )
    
    event_date_to: Optional[datetime] = Field(
        default=None,
        description="Filter events until this date (inclusive)"
    )
    
    # Artist filter
    artist_names_contains: Optional[List[str]] = Field(
        default=None,
        description="Filter events containing any of these artists"
    )
    
    # Quality filters
    min_confidence: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Minimum confidence score (0.0 to 1.0)"
    )
    
    source_type: Optional[str] = Field(
        default=None,
        description="Filter by context source type"
    )
    
    # Result limiting
    max_results: int = Field(
        default=100,
        ge=1,
        le=1000,
        description="Maximum number of results to return"
    )
    
    @field_validator("event_date_to")
    @classmethod
    def validate_dates(cls, v, info):
        """
        Ensure date range is valid.
        
        @param v: The date value to validate
        @param info: Validation info containing other field values
        @return: The validated date
        @raises: ValueError if date range is invalid
        """
        if info.data.get("event_date_from"):
            date_from = info.data["event_date_from"]
            if date_from and v and v < date_from:
                raise ValueError(
                    f"event_date_to ({v}) must be after event_date_from ({date_from})"
                )
        return v
    
    @field_validator("max_results")
    @classmethod
    def validate_max_results(cls, v):
        """
        Ensure max_results is within reasonable bounds.
        
        @param v: The max_results value to validate
        @return: The validated value
        @raises: ValueError if value is out of bounds
        """
        if v > 1000:
            raise ValueError("max_results cannot exceed 1000 for performance reasons")
        return v
    
    def to_pinecone_filter(self) -> dict:
        """
        Convert to Pinecone metadata filter format.
        
        @return: Dictionary formatted for Pinecone filtering
        @rtype: dict
        """
        filters = {}
        
        if self.source_type:
            filters["doc_type"] = self.source_type
        
        if self.min_confidence is not None:
            # This would need to be stored in Pinecone metadata
            filters["confidence"] = {"$gte": self.min_confidence}
        
        # Date filtering would require dates in Pinecone metadata
        if self.event_date_from or self.event_date_to:
            date_filter = {}
            if self.event_date_from:
                date_filter["$gte"] = int(self.event_date_from.timestamp())
            if self.event_date_to:
                date_filter["$lte"] = int(self.event_date_to.timestamp())
            if date_filter:
                filters["event_date"] = date_filter
        
        return filters if filters else None
    
    def to_firestore_query_params(self) -> dict:
        """
        Convert to Firestore query parameters.
        
        @return: Dictionary of query parameters for Firestore
        @rtype: dict
        """
        params = {}
        
        if self.city:
            params["city"] = self.city
        
        if self.venue_name:
            params["venue_name"] = self.venue_name
        
        if self.event_date_from:
            params["event_date_from"] = self.event_date_from
        
        if self.event_date_to:
            params["event_date_to"] = self.event_date_to
        
        if self.artist_names_contains:
            params["artist_names_contains"] = self.artist_names_contains
        
        if self.min_confidence is not None:
            params["min_confidence"] = self.min_confidence
        
        return params
    
    def has_filters(self) -> bool:
        """
        Check if any filters are set.
        
        @return: True if any filter is set, False otherwise
        @rtype: bool
        """
        return any([
            self.city,
            self.venue_name,
            self.event_date_from,
            self.event_date_to,
            self.artist_names_contains,
            self.min_confidence is not None,
            self.source_type
        ])
    
    model_config = {
        "json_encoders": {
            datetime: lambda v: v.isoformat() + "Z"
        }
    }
