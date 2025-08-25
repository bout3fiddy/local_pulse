"""
Pydantic schemas for API client validation.

This module defines structured data models for validating inputs and outputs
from external API services, ensuring data integrity and type safety.
"""

from datetime import datetime
from typing import List, Optional, Union
from pydantic import BaseModel, Field, field_validator, ConfigDict


class PosterAnalysisResult(BaseModel):
    """
    Structured output schema for poster analysis results.
    
    This model validates the JSON response from multimodal LLMs
    to ensure consistent data structure and types.
    """
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra='forbid'
    )
    
    event_name: str = Field(..., min_length=1, max_length=200, description="Name of the event")
    date_time: str = Field(..., min_length=1, max_length=100, description="Event date and time")
    venue_name: str = Field(..., min_length=1, max_length=150, description="Venue name")
    location: str = Field(..., min_length=1, max_length=200, description="Event location")
    artists: List[str] = Field(..., min_length=0, max_length=20, description="List of performing artists")
    price: Optional[str] = Field(None, max_length=50, description="Ticket price information")
    description: str = Field(..., max_length=1000, description="Event description")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Analysis confidence score")
    
    # Metadata fields (added automatically)
    segment_phash: Optional[str] = Field(None, description="Perceptual hash of analyzed segment")
    model: Optional[str] = Field(None, description="Model used for analysis")
    timestamp: Optional[str] = Field(None, description="Analysis timestamp")
    source: Optional[str] = Field(None, description="Analysis source")
    
    @field_validator('artists')
    @classmethod
    def validate_artists(cls, v):
        """Validate and clean artist names."""
        if not isinstance(v, list):
            return []
        
        # Clean and filter artist names
        cleaned_artists = []
        for artist in v:
            if isinstance(artist, str) and artist.strip():
                cleaned_name = artist.strip()[:100]  # Limit length
                if cleaned_name not in cleaned_artists:  # Avoid duplicates
                    cleaned_artists.append(cleaned_name)
        
        return cleaned_artists
    
    @field_validator('confidence')
    @classmethod
    def validate_confidence(cls, v):
        """Ensure confidence is a valid float between 0 and 1."""
        if not isinstance(v, (int, float)):
            return 0.5  # Default confidence for invalid values
        
        # Clamp to valid range
        return max(0.0, min(1.0, float(v)))
    
    @field_validator('date_time')
    @classmethod
    def validate_date_time(cls, v):
        """Basic validation for date_time field."""
        if not isinstance(v, str) or not v.strip():
            return "Date TBD"
        
        # Basic cleanup - remove excessive whitespace
        return ' '.join(v.split())
    
    @field_validator('price')
    @classmethod
    def validate_price(cls, v):
        """Clean and validate price information."""
        if not isinstance(v, str):
            return "Price TBD"
        
        cleaned_price = v.strip()
        if not cleaned_price:
            return "Price TBD"
        
        return cleaned_price


class PosterAnalysisInput(BaseModel):
    """
    Input schema for poster analysis requests.
    
    Validates and structures the input parameters for multimodal analysis.
    """
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True
    )
    
    image_b64: str = Field(..., min_length=100, description="Base64 encoded image data")
    segment_phash: str = Field(..., min_length=1, max_length=64, description="Perceptual hash of segment")
    custom_prompt: Optional[str] = Field(None, max_length=2000, description="Custom analysis prompt")
    model_name: str = Field(..., min_length=1, description="Model identifier")
    max_tokens: int = Field(1000, ge=100, le=4000, description="Maximum tokens for response")
    temperature: float = Field(0.1, ge=0.0, le=2.0, description="Model temperature")
    
    @field_validator('image_b64')
    @classmethod
    def validate_image_b64(cls, v):
        """Validate base64 image data."""
        if not isinstance(v, str):
            raise ValueError("Image data must be a string")
        
        # Basic validation - check if it looks like base64
        import base64
        try:
            # Try to decode a small portion to validate format
            base64.b64decode(v[:100])
        except Exception:
            raise ValueError("Invalid base64 image data")
        
        return v


class ImageProcessingConfig(BaseModel):
    """
    Configuration schema for image processing parameters.
    
    Validates settings for image encoding and optimization.
    """
    model_config = ConfigDict(validate_assignment=True)
    
    max_width: int = Field(2048, ge=256, le=4096, description="Maximum image width")
    max_height: int = Field(2048, ge=256, le=4096, description="Maximum image height")
    quality: int = Field(95, ge=50, le=100, description="JPEG quality (50-100)")
    format: str = Field("JPEG", description="Output image format")
    optimize: bool = Field(True, description="Enable image optimization")
    
    @field_validator('format')
    @classmethod
    def validate_format(cls, v):
        """Validate image format."""
        valid_formats = ['JPEG', 'PNG', 'WEBP']
        if v.upper() not in valid_formats:
            raise ValueError(f"Format must be one of: {valid_formats}")
        return v.upper()


class RetryConfig(BaseModel):
    """
    Configuration schema for retry mechanisms.
    
    Validates retry parameters for API calls.
    """
    model_config = ConfigDict(validate_assignment=True)
    
    max_retries: int = Field(3, ge=1, le=10, description="Maximum number of retry attempts")
    base_delay: float = Field(1.0, ge=0.1, le=10.0, description="Base delay between retries (seconds)")
    max_delay: float = Field(60.0, ge=1.0, le=300.0, description="Maximum delay between retries (seconds)")
    exponential_base: float = Field(2.0, ge=1.1, le=5.0, description="Exponential backoff base")
    jitter: bool = Field(True, description="Add random jitter to delays")
    
    @field_validator('max_delay')
    @classmethod
    def validate_max_delay(cls, v, info):
        """Ensure max_delay is greater than base_delay."""
        if hasattr(info, 'data') and 'base_delay' in info.data and v <= info.data['base_delay']:
            raise ValueError("max_delay must be greater than base_delay")
        return v


class APIErrorResponse(BaseModel):
    """
    Schema for API error responses.
    
    Standardizes error information from external APIs.
    """
    model_config = ConfigDict(validate_assignment=True)
    
    error_code: str = Field(..., description="Error code or type")
    error_message: str = Field(..., description="Human-readable error message")
    status_code: int = Field(..., ge=100, le=599, description="HTTP status code")
    retry_after: Optional[int] = Field(None, ge=0, description="Seconds to wait before retry")
    request_id: Optional[str] = Field(None, description="Request identifier for debugging")
    timestamp: datetime = Field(default_factory=datetime.now, description="Error timestamp")
