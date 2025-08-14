from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime

class VenueInfo(BaseModel):
    """Venue information."""
    name: Optional[str] = Field(None, description="Venue name")
    address: Optional[str] = Field(None, description="Venue address")

class DateInfo(BaseModel):
    """Date information."""
    rawText: Optional[str] = Field(None, description="Raw date text from poster")
    iso_8601: Optional[str] = Field(None, description="ISO 8601 formatted date (YYYY-MM-DD)")

class TimeInfo(BaseModel):
    """Time information."""
    rawText: Optional[str] = Field(None, description="Raw time text from poster")
    iso_24h: Optional[str] = Field(None, description="24-hour format time (HH:MM)")

class EventData(BaseModel):
    """Event data extracted from poster following hybrid pipeline schema."""
    eventName: Optional[str] = Field(None, description="Event title/name")
    artists: List[str] = Field(default_factory=list, description="List of performing artists")
    venue: VenueInfo = Field(default_factory=VenueInfo, description="Venue information")
    date: DateInfo = Field(default_factory=DateInfo, description="Date information")
    time: TimeInfo = Field(default_factory=TimeInfo, description="Time information")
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