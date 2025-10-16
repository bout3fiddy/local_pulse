"""
Data models for frontend.

@summary: Pydantic models for type-safe data handling from PostgreSQL.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel
from datetime import datetime


class SocialMedia(BaseModel):
    """
    Social media links.
    
    @type website: Optional[Dict[str, Any]]
    @ivar website: Website link with URL
    
    @type instagram: Optional[Dict[str, Any]]
    @ivar instagram: Instagram profile link
    
    @type facebook: Optional[Dict[str, Any]]
    @ivar facebook: Facebook page link
    
    @type spotify: Optional[Dict[str, Any]]
    @ivar spotify: Spotify profile link
    
    @type youtube: Optional[Dict[str, Any]]
    @ivar youtube: YouTube channel link
    """
    website: Optional[Dict[str, Any]] = None
    instagram: Optional[Dict[str, Any]] = None
    facebook: Optional[Dict[str, Any]] = None
    spotify: Optional[Dict[str, Any]] = None
    youtube: Optional[Dict[str, Any]] = None


class Entity(BaseModel):
    """
    Entity (performer or venue) with enrichment data.
    
    @type entity_id: Any
    @ivar entity_id: Database entity ID (can be int or UUID)
    
    @type name: str
    @ivar name: Entity name
    
    @type entity_type: str
    @ivar entity_type: Type (Musician, Venue, DJ, Band, etc.)
    
    @type is_musical: bool
    @ivar is_musical: Whether entity is musical (for Spotify filtering)
    
    @type description: Optional[str]
    @ivar description: Enriched description
    
    @type social_media: Optional[Any]
    @ivar social_media: Social media links (JSONB - can be dict or string)
    
    @type google_places: Optional[Any]
    @ivar google_places: Google Places data for venues (JSONB - can be dict or string)
    
    @type spotify: Optional[Any]
    @ivar spotify: Spotify data for musicians (JSONB - can be dict or string)
    """
    entity_id: Any  # Can be int or UUID
    name: str
    entity_type: str
    confidence: Optional[float] = None
    is_musical: bool = False
    description: Optional[str] = None
    social_media: Optional[Any] = None  # JSONB can come as dict or string
    google_places: Optional[Any] = None  # JSONB can come as dict or string
    spotify: Optional[Any] = None  # JSONB can come as dict or string
    google_kg: Optional[Any] = None  # JSONB can come as dict or string
    enriched_at: Optional[datetime] = None
    
    class Config:
        arbitrary_types_allowed = True


class Event(BaseModel):
    """
    Event information.
    
    @type event_id: Any
    @ivar event_id: Database event ID (can be int or UUID)
    
    @type title: str
    @ivar title: Event title
    
    @type description: Optional[str]
    @ivar description: Event description
    
    @type schedule: Optional[List[str]]
    @ivar schedule: Event dates/times
    
    @type location: Optional[str]
    @ivar location: Event location
    
    @type performers: Optional[List[str]]
    @ivar performers: List of performer names
    
    @type pricing: Optional[Any]
    @ivar pricing: Pricing information (can be dict, list, or string)
    """
    event_id: Any  # Can be int or UUID depending on schema
    title: str
    description: Optional[str] = None
    schedule: Optional[List[str]] = None
    location: Optional[str] = None
    performers: Optional[List[str]] = None
    pricing: Optional[Any] = None  # Can be dict, list, or string
    
    class Config:
        arbitrary_types_allowed = True


class Poster(BaseModel):
    """
    Poster with vision analysis.
    
    @type poster_id: str
    @ivar poster_id: UUID poster ID
    
    @type file_path: str
    @ivar file_path: GCS file path (gs://bucket/path)
    
    @type poster_text: Optional[str]
    @ivar poster_text: Extracted text from poster
    
    @type overall_theme: Optional[str]
    @ivar overall_theme: AI-analyzed theme
    
    @type visual_style: Optional[str]
    @ivar visual_style: Visual style description
    
    @type atmosphere: Optional[str]
    @ivar atmosphere: Event atmosphere
    
    @type target_audience: Optional[str]
    @ivar target_audience: Target audience description
    """
    poster_id: str
    file_path: str
    status: str
    poster_text: Optional[str] = None
    overall_theme: Optional[str] = None
    visual_style: Optional[str] = None
    atmosphere: Optional[str] = None
    target_audience: Optional[str] = None
    enriched_at: Optional[datetime] = None


class EventDetail(BaseModel):
    """
    Complete event details for rendering event page.
    
    @type poster: Poster
    @ivar poster: Poster information
    
    @type event: Event
    @ivar event: Event information
    
    @type performers: List[Entity]
    @ivar performers: List of performers (musicians, DJs, bands)
    
    @type venue: Optional[Entity]
    @ivar venue: Venue entity (if exists)
    
    @type poster_url: str
    @ivar poster_url: Signed GCS URL for poster image
    """
    poster: Poster
    event: Event
    performers: List[Entity]
    venue: Optional[Entity] = None
    poster_url: str


class EventSummary(BaseModel):
    """
    Event summary for landing page listing.
    
    @type poster_id: str
    @ivar poster_id: UUID poster ID
    
    @type title: str
    @ivar title: Event title
    
    @type schedule: Optional[List[str]]
    @ivar schedule: Event dates
    
    @type location: Optional[str]
    @ivar location: Event location
    
    @type performers: Optional[List[str]]
    @ivar performers: Performer names
    
    @type overall_theme: Optional[str]
    @ivar overall_theme: Theme description
    
    @type poster_url: str
    @ivar poster_url: Signed GCS URL
    """
    poster_id: str
    title: str
    schedule: Optional[List[str]] = None
    location: Optional[str] = None
    performers: Optional[List[str]] = None
    overall_theme: Optional[str] = None
    atmosphere: Optional[str] = None
    poster_url: str

