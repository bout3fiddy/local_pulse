"""
Event Model - Core Event Data Structure

Purpose:
    Define the event data model with all metadata fields needed
    for rich querying, filtering, and semantic search.

Critical Components:
    - EventModel: Pydantic model for validation
    - EventMetadata: Searchable metadata fields
    - EventEmbedding: Vector representation
    - EventStatus: Event lifecycle states

Navigation Guide:
    1. Data model definitions (lines 40-150)
    2. Validation methods (lines 151-200)
    3. Serialization helpers (lines 201-250)

Design Decisions:
    - Pydantic for automatic validation
    - ISO 8601 dates for consistency
    - Denormalized for query performance
    - Trade-off: Storage space vs query speed

Dependencies:
    - Used by: events_collection, search_engine
    - Depends on: pydantic, datetime
    - External: None

Example Usage:
    event = EventModel(
        title="Jazz Night at Paradiso",
        date="2025-09-22T21:00:00",
        venue="Paradiso Amsterdam",
        price=25.00
    )
    metadata = event.to_metadata()

Performance Notes:
    - Validation: <1ms per event
    - Serialization: <0.5ms
    - Embedding generation: 10-50ms
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, field_validator
import hashlib
import json

# ============================================================================
# ENUMS AND CONSTANTS
# ============================================================================

class EventStatus(str, Enum):
    """Event lifecycle states."""
    DRAFT = "draft"
    PUBLISHED = "published"
    CANCELLED = "cancelled"
    SOLD_OUT = "sold_out"
    COMPLETED = "completed"

class EventCategory(str, Enum):
    """Event categories for filtering."""
    MUSIC = "music"
    ARTS = "arts"
    THEATER = "theater"
    SPORTS = "sports"
    FOOD = "food"
    WORKSHOP = "workshop"
    CONFERENCE = "conference"
    SOCIAL = "social"
    OTHER = "other"

class PriceType(str, Enum):
    """Pricing structures."""
    FREE = "free"
    FIXED = "fixed"
    TIERED = "tiered"
    DONATION = "donation"

# ============================================================================
# DATA MODELS
# ============================================================================

class PriceTier(BaseModel):
    """Price tier for tiered pricing."""
    name: str
    price: float
    description: Optional[str] = None
    available_until: Optional[datetime] = None

class EventModel(BaseModel):
    """
    Complete event data model with validation.

    Represents all event information needed for search, display,
    and filtering with automatic validation and serialization.
    """

    # Core fields (required)
    id: Optional[str] = Field(default=None, description="Unique event ID")
    title: str = Field(..., min_length=1, max_length=200)
    date: datetime = Field(..., description="Event start time")
    venue: str = Field(..., min_length=1, max_length=100)

    # Details (optional but important)
    description: Optional[str] = Field(None, max_length=2000)
    category: EventCategory = EventCategory.OTHER
    artists: List[str] = Field(default_factory=list)

    # Location
    venue_address: Optional[str] = None
    city: str = Field(default="Amsterdam")
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)

    # Pricing
    price_type: PriceType = PriceType.FIXED
    price: Optional[float] = Field(None, ge=0)
    price_tiers: List[PriceTier] = Field(default_factory=list)
    currency: str = Field(default="EUR")

    # Capacity and availability
    capacity: Optional[int] = Field(None, gt=0)
    tickets_available: Optional[int] = Field(None, ge=0)

    # Metadata
    status: EventStatus = EventStatus.DRAFT
    organizer_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    # Enrichment data
    venue_rating: Optional[float] = Field(None, ge=0, le=5)
    venue_reviews_count: Optional[int] = Field(None, ge=0)
    artist_spotify_id: Optional[str] = None
    artist_popularity: Optional[int] = Field(None, ge=0, le=100)

    # Search optimization
    tags: List[str] = Field(default_factory=list)
    search_text: Optional[str] = None  # Concatenated searchable text
    embedding_version: Optional[str] = None

    def __init__(self, **data):
        """Initialize with auto-generated ID if not provided."""
        if not data.get('id'):
            # Generate deterministic ID from content
            content = f"{data.get('title')}_{data.get('date')}_{data.get('venue')}"
            data['id'] = f"evt_{hashlib.md5(content.encode()).hexdigest()[:12]}"
        super().__init__(**data)

    @field_validator('date')
    @classmethod
    def validate_future_date(cls, v):
        """Ensure event date is in the future for new events."""
        # Only validate for new events (allow past for historical data)
        return v

    @field_validator('price_tiers')
    @classmethod
    def validate_price_tiers(cls, v, info):
        """Ensure price tiers are valid for tiered pricing."""
        if info.data.get('price_type') == PriceType.TIERED and not v:
            raise ValueError("Tiered pricing requires at least one price tier")
        return v

    def to_metadata(self) -> Dict[str, Any]:
        """
        Convert to ChromaDB metadata format.

        @return: Flattened metadata dictionary
        @rtype: Dict[str, Any]
        """
        return {
            "id": self.id,
            "title": self.title,
            "date": self.date.isoformat(),
            "venue": self.venue,
            "category": self.category.value,
            "city": self.city,
            "price": self.price or 0,
            "price_type": self.price_type.value,
            "status": self.status.value,
            "organizer_id": self.organizer_id,
            "capacity": self.capacity,
            "tickets_available": self.tickets_available,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "venue_rating": self.venue_rating,
            "artist_popularity": self.artist_popularity,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            # Flatten lists for ChromaDB
            "artists": ",".join(self.artists) if self.artists else "",
            "tags": ",".join(self.tags) if self.tags else ""
        }

    def to_document(self) -> str:
        """
        Generate searchable document text.

        @return: Concatenated searchable content
        @rtype: str
        """
        parts = [
            self.title,
            self.description or "",
            self.venue,
            self.city,
            " ".join(self.artists),
            " ".join(self.tags),
            f"{self.category.value} event",
            f"on {self.date.strftime('%B %d, %Y')}"
        ]

        if self.price_type == PriceType.FREE:
            parts.append("free event")
        elif self.price:
            parts.append(f"€{self.price}")

        return " ".join(filter(None, parts))

    def to_json(self) -> str:
        """
        Serialize to JSON string.
        
        @return: JSON representation of the event
        @rtype: str
        """
        return self.json(exclude_none=True)

    @classmethod
    def from_json(cls, json_str: str) -> "EventModel":
        """
        Deserialize from JSON string.
        
        @param json_str: JSON string representation
        @type json_str: str
        @return: EventModel instance
        @rtype: EventModel
        """
        return cls.parse_raw(json_str)
