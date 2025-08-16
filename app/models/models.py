from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime

class VenueInfo(BaseModel):
    """Venue information."""
    name: Optional[str] = Field(None, description="Venue name")
    address: Optional[str] = Field(None, description="Venue address")

class DateInfo(BaseModel):
    """Comprehensive date information for events."""
    rawText: Optional[str] = Field(None, description="Raw date text from poster")
    iso_startDate: Optional[str] = Field(None, description="Event start date (YYYY-MM-DD)")
    iso_endDate: Optional[str] = Field(None, description="Event end date (YYYY-MM-DD) for multi-day events")
    recurrenceRule: Optional[str] = Field(None, description="Recurrence pattern for recurring events")

class TimeInfo(BaseModel):
    """Time information."""
    rawText: Optional[str] = Field(None, description="Raw time text from poster")
    iso_24h: Optional[str] = Field(None, description="24-hour format time (HH:MM)")

class PriceInfo(BaseModel):
    """Pricing information."""
    rawText: Optional[str] = Field(None, description="Raw price text from poster")
    amount: Optional[float] = Field(None, description="Numeric price amount")
    currency: Optional[str] = Field(None, description="Currency code (ISO 4217)")
    isFree: bool = Field(False, description="Whether the event is free")

class TicketingInfo(BaseModel):
    """Ticketing platform information."""
    platform: Optional[str] = Field(None, description="Ticketing platform name")
    url: Optional[str] = Field(None, description="Ticket purchase URL")

class SocialMediaHandle(BaseModel):
    """Social media handle information."""
    platform: str = Field(..., description="Social media platform name")
    handle: str = Field(..., description="Handle/username without @ symbol")

class ContactInfo(BaseModel):
    """Contact information."""
    website: Optional[str] = Field(None, description="Website URL")
    email: Optional[str] = Field(None, description="Email address")
    socialMedia: List[SocialMediaHandle] = Field(default_factory=list, description="Social media handles")

class EventData(BaseModel):
    """Event data extracted from poster following comprehensive v3.0 schema."""
    eventName: Optional[str] = Field(None, description="Event title/name")
    categories: List[str] = Field(default_factory=list, description="Event categories")
    artists: List[str] = Field(default_factory=list, description="List of performing artists")
    venue: VenueInfo = Field(default_factory=VenueInfo, description="Venue information")
    date: DateInfo = Field(default_factory=DateInfo, description="Comprehensive date information")
    time: TimeInfo = Field(default_factory=TimeInfo, description="Time information")
    price: PriceInfo = Field(default_factory=PriceInfo, description="Pricing information")
    ticketing: TicketingInfo = Field(default_factory=TicketingInfo, description="Ticketing platform information")
    contactInfo: ContactInfo = Field(default_factory=ContactInfo, description="Contact information")
    sponsors: List[str] = Field(default_factory=list, description="List of sponsors")
    qrCodeURL: Optional[str] = Field(None, description="Decoded QR code URL")
    fullExtractedText: Optional[str] = Field(None, description="All extracted text from poster")
    detectedLanguage: Optional[str] = Field(None, description="Detected language (ISO 639-1 code)")
    extractionConfidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="LLM extraction confidence score")
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Overall processing confidence score")
    validation_passed: Optional[bool] = Field(None, description="Whether validation passed")
    validation_score: Optional[float] = Field(None, ge=0.0, le=1.0, description="Validation score")

# Legacy EventData for backward compatibility
class LegacyEventData(BaseModel):
    """Legacy model for extracted event information (backward compatibility)."""
    title: Optional[str] = Field(None, description="Event title")
    artists: List[str] = Field(default_factory=list, description="List of performing artists")
    venue: Optional[str] = Field(None, description="Event venue name")
    date: Optional[str] = Field(None, description="Event date in YYYY-MM-DD format")
    time: Optional[str] = Field(None, description="Event time in HH:MM format")
    language: str = Field("en", description="Detected language code")
    confidence: float = Field(0.0, ge=0.0, le=1.0, description="Confidence score for extraction")

class ProcessingResponse(BaseModel):
    """Response model for single image processing."""
    events: List[EventData] = Field(default_factory=list, description="Extracted event information")
    total_posters: int = Field(0, description="Number of posters detected in image")
    debug_poster_paths: List[str] = Field(default_factory=list, description="Paths to saved segmented poster images for debugging")
    processing_time: str = Field(..., description="ISO timestamp of processing completion")
    success: bool = Field(True, description="Whether processing was successful")
    error: Optional[str] = Field(None, description="Error message if processing failed")

class BatchResult(BaseModel):
    """Result for a single image in batch processing."""
    filename: str = Field(..., description="Original filename")
    success: bool = Field(True, description="Whether processing was successful")
    events: List[EventData] = Field(default_factory=list, description="Extracted event information")
    total_posters: int = Field(0, description="Number of posters detected")
    error: Optional[str] = Field(None, description="Error message if processing failed")

class BatchProcessingResponse(BaseModel):
    """Response model for batch image processing."""
    results: List[BatchResult] = Field(default_factory=list, description="Results for each image")
    total_images: int = Field(0, description="Total number of images processed")
    processing_time: str = Field(..., description="ISO timestamp of processing completion")
    error: Optional[str] = Field(None, description="Overall error message if batch processing failed")

class HealthResponse(BaseModel):
    """Response model for health check endpoint."""
    status: str = Field(..., description="Service status")
    timestamp: str = Field(..., description="Current timestamp")
    services: dict = Field(..., description="Status of individual services")

class APIInfo(BaseModel):
    """Response model for root endpoint."""
    message: str = Field(..., description="API description")
    version: str = Field(..., description="API version")
    endpoints: dict = Field(..., description="Available endpoints")