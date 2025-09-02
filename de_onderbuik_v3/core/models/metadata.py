"""
MetadataDocument model for Firestore storage

This module defines the MetadataDocument model used for storing structured
metadata extracted from contexts, following Phase 1 specifications.

Key Features:
- Structured event metadata (city, venue, date, artists)
- Field-level confidence scores from extraction
- Correlation with ContextDocument via shared ID
- Comprehensive validation

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional

from pydantic import Field, field_validator

from .base import IdentifiedModel


class EventType(str, Enum):
    """Enumeration of possible event types."""
    CONCERT = "concert"
    FESTIVAL = "festival"
    DJ_SET = "dj_set"
    OPEN_MIC = "open_mic"
    OTHER = "other"


class MetadataDocument(IdentifiedModel):
    """
    Structured metadata for events extracted from contexts.
    
    This model stores the structured information extracted from context
    documents using LangExtract. It's designed for precise filtering
    and querying in Firestore.
    
    Attributes:
        city: Event city location (required)
        venue_name: Name of the venue (required)
        event_date: Date and time of the event (required)
        artist_names: List of performing artists (required)
        genre: Musical genre (optional)
        ticket_price: Ticket price in euros (optional)
        event_type: Type of event (optional)
        confidence_scores: Field-level extraction confidence
    """
    
    # Required fields
    city: str = Field(
        ...,
        max_length=100,
        description="City where the event takes place"
    )
    
    venue_name: str = Field(
        ...,
        max_length=200,
        description="Name of the venue hosting the event"
    )
    
    event_date: datetime = Field(
        ...,
        description="Date and time of the event (UTC)"
    )
    
    artist_names: List[str] = Field(
        ...,
        min_items=1,
        max_items=50,
        description="List of performing artists"
    )
    
    # Optional fields
    genre: Optional[str] = Field(
        default=None,
        max_length=50,
        description="Musical genre of the event"
    )
    
    ticket_price: Optional[float] = Field(
        default=None,
        ge=0,
        le=10000,
        description="Ticket price in euros"
    )
    
    event_type: Optional[EventType] = Field(
        default=None,
        description="Type of event"
    )
    
    # Extraction metadata
    confidence_scores: Dict[str, float] = Field(
        default_factory=dict,
        description="Field-level confidence scores from extraction (0-1)"
    )
    
    @field_validator("city", "venue_name")
    @classmethod
    def validate_trimmed_strings(cls, v):
        """
        Ensure city and venue names are properly trimmed.
        
        @param v: The string value to validate
        @return: The trimmed string
        @raises: ValueError if string is empty after trimming
        """
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("Value cannot be empty after trimming")
        return trimmed
    
    @field_validator("event_date")
    @classmethod
    def validate_event_date(cls, v):
        """
        Ensure event date is timezone-aware and not too far in the past.
        
        @param v: The datetime value to validate
        @return: The validated datetime
        @raises: ValueError if date is invalid
        """
        if v.tzinfo is None:
            raise ValueError("Event date must be timezone-aware")
        
        # For new events, check they're not in the distant past
        # (Allow some past dates for recently passed events)
        min_date = datetime.utcnow().replace(tzinfo=v.tzinfo) - timedelta(days=30)
        if v < min_date:
            raise ValueError(f"Event date {v} is too far in the past (more than 30 days)")
        
        return v
    
    @field_validator("artist_names")
    @classmethod
    def validate_artist_names(cls, v):
        """
        Ensure artist names are non-empty strings.
        
        @param v: The list of artist names to validate
        @return: The validated list
        @raises: ValueError if any name is empty
        """
        validated = []
        for name in v:
            trimmed = name.strip()
            if not trimmed:
                raise ValueError("Artist names cannot be empty")
            validated.append(trimmed)
        
        # Remove duplicates while preserving order
        seen = set()
        unique = []
        for name in validated:
            if name.lower() not in seen:
                seen.add(name.lower())
                unique.append(name)
        
        return unique
    
    @field_validator("confidence_scores")
    @classmethod
    def validate_confidence_scores(cls, v):
        """
        Ensure confidence scores are between 0 and 1.
        
        @param v: The confidence scores dictionary to validate
        @return: The validated dictionary
        @raises: ValueError if any score is out of range
        """
        for field, score in v.items():
            if not 0 <= score <= 1:
                raise ValueError(
                    f"Confidence score for {field} must be between 0 and 1, got {score}"
                )
        return v
    
    def to_firestore_dict(self) -> dict:
        """
        Convert to Firestore document format.
        
        @return: Dictionary formatted for Firestore
        @rtype: dict
        """
        doc = self.dict(exclude_none=True)
        
        # Convert datetime to Firestore timestamp format
        doc["event_date"] = self.event_date
        doc["created_at"] = self.created_at
        if self.updated_at:
            doc["updated_at"] = self.updated_at
        
        # Convert enum to string if present
        if self.event_type:
            doc["event_type"] = self.event_type.value
        
        return doc
    
    def get_search_keywords(self) -> List[str]:
        """
        Generate search keywords from metadata.
        
        @return: List of lowercase keywords for search indexing
        @rtype: List[str]
        """
        keywords = []
        
        # Add city
        keywords.append(self.city.lower())
        
        # Add venue name words
        keywords.extend(self.venue_name.lower().split())
        
        # Add artist names
        for artist in self.artist_names:
            keywords.extend(artist.lower().split())
        
        # Add genre if present
        if self.genre:
            keywords.append(self.genre.lower())
        
        # Remove duplicates and return
        return list(set(keywords))
    
    def get_overall_confidence(self) -> float:
        """
        Calculate overall confidence score from field scores.
        
        @return: Average confidence across all scored fields
        @rtype: float
        """
        if not self.confidence_scores:
            return 0.0
        
        return sum(self.confidence_scores.values()) / len(self.confidence_scores)
    
    model_config = {
        "use_enum_values": True,
        "json_encoders": {
            datetime: lambda v: v.isoformat() + "Z"
        }
    }
