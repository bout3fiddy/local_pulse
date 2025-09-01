"""
Extraction result models for Phase 2 Hybrid Extraction

This module defines models for extraction results including both
narrative contexts and structured metadata from image processing.

Key Features:
- HybridExtractionResult for combined context and metadata
- NarrativeContext for natural language descriptions
- ExtractedMetadata for structured information with grounding
- Field-level confidence scores and groundings
- Processing metrics and validation

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .base import TimestampedModel


class ExtractionConfidence(str, Enum):
    """Confidence levels for extraction results."""
    HIGH = "high"  # > 0.85
    MEDIUM = "medium"  # 0.60 - 0.85
    LOW = "low"  # < 0.60


class ParticipantRole(str, Enum):
    """Types of event participants."""
    ARTIST = "artist"
    BAND = "band"
    DJ = "dj"
    SPEAKER = "speaker"
    ORGANIZER = "organizer"
    HOST = "host"
    PERFORMER = "performer"
    COMEDIAN = "comedian"
    INSTRUCTOR = "instructor"
    PANELIST = "panelist"
    MODERATOR = "moderator"
    PRESENTER = "presenter"
    FACILITATOR = "facilitator"
    CURATOR = "curator"
    COLLECTIVE = "collective"
    ENSEMBLE = "ensemble"
    ORCHESTRA = "orchestra"
    CHOIR = "choir"
    COMPANY = "company"
    OTHER = "other"


class EventParticipant(BaseModel):
    """
    Represents a participant in an event.
    
    This model handles any type of participant - artists, speakers,
    organizers, hosts, etc. - providing flexibility for different
    event types.
    """
    
    name: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Name of the participant"
    )
    
    role: ParticipantRole = Field(
        ...,
        description="Role or type of participant"
    )
    
    @classmethod
    def from_artist_name(cls, name: str) -> "EventParticipant":
        """Create a participant from a legacy artist name."""
        return cls(name=name, role=ParticipantRole.ARTIST)


class GroundingInfo(BaseModel):
    """
    Grounding information for an extracted field.
    
    Tracks where in the source image/text the information was found,
    providing transparency and traceability for extracted data.
    """
    
    field_name: str = Field(
        ...,
        description="Name of the field this grounding is for"
    )
    
    text_snippet: str = Field(
        ...,
        description="The actual text from the source that was extracted"
    )
    
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Confidence score for this extraction (0-1)"
    )
    
    bounding_box: Optional[Dict[str, float]] = Field(
        default=None,
        description="Optional bounding box coordinates if available"
    )
    
    @property
    def confidence_level(self) -> ExtractionConfidence:
        """Get confidence level enum based on score."""
        if self.confidence_score > 0.85:
            return ExtractionConfidence.HIGH
        elif self.confidence_score >= 0.60:
            return ExtractionConfidence.MEDIUM
        else:
            return ExtractionConfidence.LOW


class NarrativeContext(BaseModel):
    """
    Natural language narrative context generated from an image.
    
    This represents the flowing prose description optimized for
    semantic search and LLM consumption.
    """
    
    content: str = Field(
        ...,
        min_length=200,
        max_length=3200,
        description="Natural language description of the poster/event"
    )
    
    word_count: int = Field(
        ...,
        ge=50,
        description="Word count of the narrative"
    )
    
    readability_score: Optional[float] = Field(
        default=None,
        ge=0,
        le=100,
        description="Flesch reading ease score (higher = easier to read)"
    )
    
    includes_inference: bool = Field(
        default=False,
        description="Whether the narrative includes inferred context"
    )
    
    generation_model: str = Field(
        ...,
        description="Model used to generate the narrative"
    )
    
    generation_time_ms: int = Field(
        ...,
        ge=0,
        description="Time taken to generate narrative in milliseconds"
    )
    
    @field_validator("content")
    @classmethod
    def validate_content_quality(cls, v):
        """
        Ensure content is natural language, not structured data.
        
        @param v: The content to validate
        @return: The validated content
        @raises: ValueError if content appears to be structured data
        """
        # Check for structured data indicators
        structured_indicators = ["{", "}", "[", "]", "JSON", "```", "<", ">"]
        for indicator in structured_indicators:
            if v.count(indicator) > 2:  # Allow occasional use but not structured
                raise ValueError(
                    f"Content appears to be structured data, not natural language. Found multiple '{indicator}'"
                )
        
        # Ensure minimum sentence count (rough check)
        sentence_endings = v.count('.') + v.count('!') + v.count('?')
        if sentence_endings < 3:
            raise ValueError(
                "Content must contain at least 3 sentences for proper narrative"
            )
        
        return v
    
    @model_validator(mode="after")
    def compute_word_count(self):
        """Auto-compute word count if not provided."""
        if self.content:
            self.word_count = len(self.content.split())
        return self


class ExtractedMetadata(BaseModel):
    """
    Structured metadata extracted from an image using LangExtract.
    
    Contains the structured fields with their values, confidence scores,
    and grounding information for transparency.
    """
    
    # Core extracted fields
    city: Optional[str] = Field(
        default=None,
        description="Extracted city name"
    )
    
    venue_name: Optional[str] = Field(
        default=None,
        description="Extracted venue name"
    )
    
    event_date: Optional[datetime] = Field(
        default=None,
        description="Extracted event date and time"
    )
    
    participants: List[EventParticipant] = Field(
        default_factory=list,
        description="List of event participants (artists, speakers, organizers, etc.)"
    )
    
    # Legacy field for backward compatibility (will be deprecated)
    artist_names: List[str] = Field(
        default_factory=list,
        description="DEPRECATED: Use participants instead. List of extracted artist names"
    )
    
    event_type: Optional[str] = Field(
        default=None,
        description="Type of event (concert, festival, etc.)"
    )
    
    price_min: Optional[float] = Field(
        default=None,
        ge=0,
        description="Minimum ticket price"
    )
    
    price_max: Optional[float] = Field(
        default=None,
        ge=0,
        description="Maximum ticket price"
    )
    
    language: Optional[str] = Field(
        default=None,
        description="Language of the poster (en, nl, mixed)"
    )
    
    # Extraction metadata
    groundings: List[GroundingInfo] = Field(
        default_factory=list,
        description="Grounding information for each extracted field"
    )
    
    overall_confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Overall confidence score for the extraction"
    )
    
    extraction_model: str = Field(
        ...,
        description="Model used for extraction"
    )
    
    extraction_time_ms: int = Field(
        ...,
        ge=0,
        description="Time taken for extraction in milliseconds"
    )
    
    @field_validator("price_max")
    @classmethod
    def validate_price_range(cls, v, info):
        """Ensure price_max >= price_min if both are set."""
        if v is not None and info.data.get("price_min") is not None:
            if v < info.data["price_min"]:
                raise ValueError(
                    f"price_max ({v}) must be >= price_min ({info.data['price_min']})"
                )
        return v
    
    def get_grounding_for_field(self, field_name: str) -> Optional[GroundingInfo]:
        """
        Get grounding information for a specific field.
        
        @param field_name: Name of the field to get grounding for
        @return: GroundingInfo if found, None otherwise
        """
        for grounding in self.groundings:
            if grounding.field_name == field_name:
                return grounding
        return None
    
    def has_required_fields(self) -> bool:
        """Check if all required fields are present."""
        return all([
            self.city is not None,
            self.venue_name is not None,
            self.event_date is not None,
            # At least one participant or legacy artist name
            len(self.participants) > 0 or len(self.artist_names) > 0
        ])
    
    @model_validator(mode="after")
    def sync_participants_and_artists(self):
        """Sync participants with legacy artist_names field."""
        # If we have artist_names but no participants, convert them
        if self.artist_names and not self.participants:
            self.participants = [
                EventParticipant.from_artist_name(name) 
                for name in self.artist_names
            ]
        # If we have participants, extract artist-role participants to artist_names
        elif self.participants:
            self.artist_names = [
                p.name for p in self.participants 
                if p.role in [ParticipantRole.ARTIST, ParticipantRole.BAND, ParticipantRole.DJ]
            ]
        return self
    
    def get_confidence_level(self) -> ExtractionConfidence:
        """Get overall confidence level."""
        if self.overall_confidence > 0.85:
            return ExtractionConfidence.HIGH
        elif self.overall_confidence >= 0.60:
            return ExtractionConfidence.MEDIUM
        else:
            return ExtractionConfidence.LOW


class HybridExtractionResult(TimestampedModel):
    """
    Combined result from parallel hybrid extraction.
    
    Contains both the narrative context for semantic search and
    the structured metadata for precise filtering, along with
    processing metrics and validation status.
    """
    
    # Core extraction results
    narrative_context: NarrativeContext = Field(
        ...,
        description="Natural language context for semantic search"
    )
    
    structured_metadata: ExtractedMetadata = Field(
        ...,
        description="Structured metadata for filtering"
    )
    
    # Processing information
    image_hash: str = Field(
        ...,
        description="Perceptual hash of the source image"
    )
    
    total_processing_time_ms: int = Field(
        ...,
        ge=0,
        description="Total time for complete extraction"
    )
    
    parallel_execution: bool = Field(
        default=True,
        description="Whether extractions ran in parallel"
    )
    
    # Validation and quality
    validation_status: str = Field(
        default="pending",
        description="Validation status (pending, validated, failed)"
    )
    
    validation_errors: List[str] = Field(
        default_factory=list,
        description="List of validation errors if any"
    )
    
    requires_review: bool = Field(
        default=False,
        description="Whether this extraction needs manual review"
    )
    
    # Deduplication info
    is_duplicate: bool = Field(
        default=False,
        description="Whether this is a duplicate of existing content"
    )
    
    duplicate_of: Optional[str] = Field(
        default=None,
        description="ID of the original content if duplicate"
    )
    
    similarity_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Similarity score to original if duplicate"
    )
    
    @model_validator(mode="after")
    def validate_extraction_quality(self):
        """
        Validate the quality of the extraction and set status.
        
        @return: The validated model
        """
        errors = []
        
        # Check narrative quality
        if self.narrative_context.word_count < 200:
            errors.append(f"Narrative too short: {self.narrative_context.word_count} words")
        
        # Check metadata completeness
        if not self.structured_metadata.has_required_fields():
            errors.append("Missing required metadata fields")
        
        # Check confidence levels
        if self.structured_metadata.overall_confidence < 0.60:
            errors.append(f"Low extraction confidence: {self.structured_metadata.overall_confidence:.2f}")
        
        # Check for entity presence in narrative
        required_entities = []
        if self.structured_metadata.venue_name:
            required_entities.append(self.structured_metadata.venue_name)
        if self.structured_metadata.city:
            required_entities.append(self.structured_metadata.city)
        
        narrative_lower = self.narrative_context.content.lower()
        missing_entities = [
            entity for entity in required_entities 
            if entity.lower() not in narrative_lower
        ]
        
        if missing_entities:
            errors.append(f"Entities missing from narrative: {', '.join(missing_entities)}")
        
        # Set validation status
        if errors:
            self.validation_errors = errors
            self.validation_status = "failed"
            self.requires_review = True
        else:
            self.validation_status = "validated"
        
        return self
    
    def merge_with(self, other: "HybridExtractionResult") -> "HybridExtractionResult":
        """
        Merge this extraction result with another (for deduplication).
        
        @param other: Another extraction result to merge with
        @return: New merged extraction result
        """
        # Use the longer narrative
        merged_narrative = (
            self.narrative_context 
            if self.narrative_context.word_count >= other.narrative_context.word_count
            else other.narrative_context
        )
        
        # Use higher confidence metadata
        merged_metadata = (
            self.structured_metadata
            if self.structured_metadata.overall_confidence >= other.structured_metadata.overall_confidence
            else other.structured_metadata
        )
        
        # Combine validation errors
        merged_errors = list(set(self.validation_errors + other.validation_errors))
        
        return HybridExtractionResult(
            narrative_context=merged_narrative,
            structured_metadata=merged_metadata,
            image_hash=self.image_hash,  # Keep original hash
            total_processing_time_ms=min(self.total_processing_time_ms, other.total_processing_time_ms),
            parallel_execution=self.parallel_execution and other.parallel_execution,
            validation_errors=merged_errors,
            requires_review=len(merged_errors) > 0,
            is_duplicate=False,  # Merged result is not a duplicate
            duplicate_of=None,
            similarity_score=None
        )
    
    def to_context_document(self, embeddings: List[float]) -> dict:
        """
        Convert to ContextDocument format for storage.
        
        @param embeddings: The embedding vector for the narrative
        @return: Dictionary ready for ContextDocument creation
        """
        from .context import SourceType
        
        return {
            "content": self.narrative_context.content,
            "embeddings": embeddings,
            "source_type": SourceType.POSTER,
            "source_refs": [self.image_hash],
            "enrichment_count": 0
        }
    
    def to_metadata_document(self) -> dict:
        """
        Convert to MetadataDocument format for storage.
        
        @return: Dictionary ready for MetadataDocument creation
        """
        return {
            "city": self.structured_metadata.city,
            "venue_name": self.structured_metadata.venue_name,
            "event_date": self.structured_metadata.event_date,
            "participants": [
                {"name": p.name, "role": p.role} 
                for p in self.structured_metadata.participants
            ],
            "artist_names": self.structured_metadata.artist_names,  # Legacy field
            "genre": None,  # Would need additional extraction
            "ticket_price": self.structured_metadata.price_min,
            "event_type": self.structured_metadata.event_type,
            "confidence_scores": {
                grounding.field_name: grounding.confidence_score
                for grounding in self.structured_metadata.groundings
            }
        }
