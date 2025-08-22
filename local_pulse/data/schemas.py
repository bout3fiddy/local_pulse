"""
Pydantic schemas for Local Pulse enrichment pipeline.

This module defines data models for the asynchronous enrichment pipeline,
including caching structures for venues and artists.
"""

from pydantic import BaseModel, HttpUrl, Field, field_validator
from typing import List, Optional, Union
from enum import Enum
from datetime import datetime


class EnrichmentStatus(str, Enum):
    """Status of enrichment for cached entities."""
    SUCCESS = "success"
    NOT_FOUND = "not_found"  # For when Tavily finds nothing
    PENDING = "pending"


class CachedVenue(BaseModel):
    """Cached venue information with enrichment status."""
    name: str
    city: str
    enrichment_status: EnrichmentStatus = EnrichmentStatus.PENDING
    address: Optional[str] = None
    googleMapsUrl: Optional[Union[HttpUrl, str]] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    @field_validator('googleMapsUrl', mode='before')
    @classmethod
    def validate_google_maps_url(cls, v):
        """Allow both HttpUrl and string for googleMapsUrl."""
        if v is None or v == "":
            return None
        return v


class CachedArtist(BaseModel):
    """Cached artist information with enrichment status."""
    name: str
    enrichment_status: EnrichmentStatus = EnrichmentStatus.PENDING
    genres: Optional[List[str]] = None
    social_link: Optional[Union[HttpUrl, str]] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    @field_validator('social_link', mode='before')
    @classmethod
    def validate_social_link(cls, v):
        """Allow both HttpUrl and string for social_link."""
        if v is None or v == "":
            return None
        return v


class VenueInfo(BaseModel):
    """Venue information from event extraction."""
    name: Optional[str] = None
    address: Optional[str] = None
    locationDetails: Optional[str] = None


class DateInfo(BaseModel):
    """Date information from event extraction."""
    rawText: Optional[str] = None
    startDate_iso_8601: Optional[str] = None
    endDate_iso_8601: Optional[str] = None


class TimeInfo(BaseModel):
    """Time information from event extraction."""
    rawText: Optional[str] = None
    startTime_24h: Optional[str] = None
    endTime_24h: Optional[str] = None


class PriceInfo(BaseModel):
    """Price information from event extraction."""
    rawText: Optional[str] = None
    priceDescription: Optional[str] = None
    priceRange: Optional[List[Optional[float]]] = None
    currency: Optional[str] = None
    isFree: bool = False


class SocialMediaInfo(BaseModel):
    """Social media information."""
    platform: Optional[str] = None
    handle: Optional[str] = None


class ContactInfo(BaseModel):
    """Contact information from event extraction."""
    website: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    socialMedia: List[SocialMediaInfo] = Field(default_factory=list)


class EventData(BaseModel):
    """Complete event data structure matching the extraction schema."""
    eventName: Optional[str] = None
    artists: List[str] = Field(default_factory=list)
    venue: VenueInfo = Field(default_factory=VenueInfo)
    date: DateInfo = Field(default_factory=DateInfo)
    time: TimeInfo = Field(default_factory=TimeInfo)
    price: PriceInfo = Field(default_factory=PriceInfo)
    contactInfo: ContactInfo = Field(default_factory=ContactInfo)
    sponsors: List[str] = Field(default_factory=list)
    qrCodeURL: Optional[str] = None
    fullExtractedText: str = ""
    detectedLanguage: Optional[str] = None
    extractionConfidence: float = 0.0


class EnrichmentResult(BaseModel):
    """Result of the enrichment process."""
    event_id: str
    enriched_venue: Optional[CachedVenue] = None
    enriched_artists: List[CachedArtist] = Field(default_factory=list)
    enrichment_timestamp: datetime = Field(default_factory=datetime.utcnow)
    success: bool = True
    error_message: Optional[str] = None
