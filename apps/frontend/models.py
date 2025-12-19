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
    @ivar description: Event-agnostic entity biography
    
    @type event_role: Optional[str]
    @ivar event_role: Event-specific role (e.g., "hosting jam session", "headlining")
    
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
    description: Optional[str] = None  # Event-agnostic biography
    event_role: Optional[str] = None  # Event-specific role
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
    @ivar schedule: Event dates/times (legacy text)
    
    @type event_datetime: Optional[datetime]
    @ivar event_datetime: Primary event datetime (structured)
    
    @type event_datetimes: Optional[List[datetime]]
    @ivar event_datetimes: All event datetimes (structured)
    
    @type location: Optional[str]
    @ivar location: Event location
    
    @type performers: Optional[List[str]]
    @ivar performers: List of performer names
    
    @type pricing: Optional[Any]
    @ivar pricing: Pricing information (can be dict, list, or string)
    
    @type is_recurring: bool
    @ivar is_recurring: Whether the event is recurring
    
    @type recurrence_pattern: Optional[str]
    @ivar recurrence_pattern: Recurrence pattern (e.g., "every_tuesday", "weekly")
    
    @type is_multi_day: bool
    @ivar is_multi_day: Whether the event is part of a multi-date poster
    
    @type event_page_url: Optional[str]
    @ivar event_page_url: URL to the specific event page on the venue/organizer website
    
    @type is_series_instance: bool
    @ivar is_series_instance: Whether the event is part of a recurring series
    
    @type series_name: Optional[str]
    @ivar series_name: Name of the series if is_series_instance is true
    
    @type is_cancelled: bool
    @ivar is_cancelled: Whether the event has been cancelled
    
    @type is_sold_out: bool
    @ivar is_sold_out: Whether the event is sold out
    
    @type is_postponed: bool
    @ivar is_postponed: Whether the event has been postponed
    """
    event_id: Any  # Can be int or UUID depending on schema
    title: str
    description: Optional[str] = None
    schedule: Optional[List[str]] = None
    event_datetime: Optional[datetime] = None
    event_datetimes: Optional[List[datetime]] = None
    location: Optional[str] = None
    performers: Optional[List[str]] = None
    pricing: Optional[Any] = None  # Can be dict, list, or string
    event_page_url: Optional[str] = None
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None
    is_cancelled: bool = False
    is_sold_out: bool = False
    is_postponed: bool = False
    is_multi_day: bool = False
    is_series_instance: bool = False
    series_name: Optional[str] = None
    
    class Config:
        arbitrary_types_allowed = True


class VisionContext(BaseModel):
    """
    Vision context from vision_analysis table.
    
    @type event_type: Optional[str]
    @ivar event_type: Event type (music/art/activism/etc)
    
    @type overall_theme: Optional[str]
    @ivar overall_theme: Overall theme description
    
    @type visual_style: Optional[str]
    @ivar visual_style: Visual style description
    
    @type atmosphere_tags: Optional[List[str]]
    @ivar atmosphere_tags: Atmosphere descriptors
    
    @type audience_tags: Optional[List[str]]
    @ivar audience_tags: Target audience descriptors
    
    @type genre_hints: Optional[List[str]]
    @ivar genre_hints: Musical genre hints (for music events)
    
    @type movement_tags: Optional[List[str]]
    @ivar movement_tags: Movement tags (for activism events)
    
    @type art_style_tags: Optional[List[str]]
    @ivar art_style_tags: Art style tags (for art events)
    
    @type notable_clues: Optional[List[str]]
    @ivar notable_clues: Notable visual clues from poster
    """
    event_type: Optional[str] = None
    overall_theme: Optional[str] = None
    visual_style: Optional[str] = None
    atmosphere_tags: Optional[List[str]] = None
    audience_tags: Optional[List[str]] = None
    genre_hints: Optional[List[str]] = None
    movement_tags: Optional[List[str]] = None
    art_style_tags: Optional[List[str]] = None
    notable_clues: Optional[List[str]] = None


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
    @ivar atmosphere: Event atmosphere (legacy comma-separated)
    
    @type atmosphere_tags: Optional[List[str]]
    @ivar atmosphere_tags: Event atmosphere (array)
    
    @type target_audience: Optional[str]
    @ivar target_audience: Target audience (legacy comma-separated)
    
    @type audience_tags: Optional[List[str]]
    @ivar audience_tags: Target audience (array)
    
    @type website_url: Optional[str]
    @ivar website_url: Website URL (from QR codes, etc.)
    
    @type website_source: Optional[str]
    @ivar website_source: Source of website URL
    
    @type user_provided_urls: Optional[List[str]]
    @ivar user_provided_urls: URLs provided by user during upload
    
    @type ticketing_url: Optional[str]
    @ivar ticketing_url: Ticketing URL provided by user
    
    @type uploaded_by: Optional[str]
    @ivar uploaded_by: Email of user who uploaded the poster
    """
    poster_id: str
    file_path: str
    status: str
    poster_text: Optional[str] = None
    overall_theme: Optional[str] = None
    visual_style: Optional[str] = None
    atmosphere: Optional[str] = None
    atmosphere_tags: Optional[List[str]] = None
    target_audience: Optional[str] = None
    audience_tags: Optional[List[str]] = None
    website_url: Optional[str] = None
    website_source: Optional[str] = None
    user_provided_urls: Optional[List[str]] = None
    ticketing_url: Optional[str] = None
    vision_status: Optional[str] = None
    vision_completed_at: Optional[datetime] = None
    enriched_at: Optional[datetime] = None
    uploaded_by: Optional[str] = None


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
    
    @type vision_context: Optional[VisionContext]
    @ivar vision_context: Vision analysis context
    """
    poster: Poster
    event: Event
    performers: List[Entity]
    venue: Optional[Entity] = None
    poster_url: str
    vision_context: Optional[VisionContext] = None


class EventSummary(BaseModel):
    """
    Event summary for landing page listing.
    
    @type poster_id: str
    @ivar poster_id: UUID poster ID
    
    @type title: str
    @ivar title: Event title
    
    @type schedule: Optional[List[str]]
    @ivar schedule: Event dates (legacy text)
    
    @type event_datetime: Optional[datetime]
    @ivar event_datetime: Primary event datetime (structured)
    
    @type event_datetimes: Optional[List[datetime]]
    @ivar event_datetimes: All event datetimes for multi-day events (structured)
    
    @type location: Optional[str]
    @ivar location: Event location
    
    @type venue_name: Optional[str]
    @ivar venue_name: Venue name from Google Places
    
    @type venue_city: Optional[str]
    @ivar venue_city: City extracted from venue Google Places data
    
    @type performers: Optional[List[str]]
    @ivar performers: Performer names
    
    @type overall_theme: Optional[str]
    @ivar overall_theme: Theme description
    
    @type atmosphere_tags: Optional[List[str]]
    @ivar atmosphere_tags: Atmosphere tags
    
    @type poster_url: str
    @ivar poster_url: Signed GCS URL
    
    @type vision_context: Optional[VisionContext]
    @ivar vision_context: Vision analysis context
    
    @type is_recurring: bool
    @ivar is_recurring: Whether the event is recurring
    
    @type recurrence_pattern: Optional[str]
    @ivar recurrence_pattern: Recurrence pattern (e.g., "every_tuesday", "weekly")
    
    @type is_multi_day: bool
    @ivar is_multi_day: Whether the event is part of a multi-date poster
    
    @type is_series_instance: bool
    @ivar is_series_instance: Whether the event is part of a recurring series
    
    @type series_name: Optional[str]
    @ivar series_name: Name of the series if is_series_instance is true
    
    @type is_rejected: bool
    @ivar is_rejected: Whether the poster was rejected by content moderation
    
    @type rejection_reason: Optional[str]
    @ivar rejection_reason: Rejection category if rejected
    
    @type rejection_details: Optional[str]
    @ivar rejection_details: Human-readable rejection explanation
    """
    poster_id: str
    title: str
    schedule: Optional[List[str]] = None
    event_datetime: Optional[datetime] = None
    event_datetimes: Optional[List[datetime]] = None
    location: Optional[str] = None
    venue_name: Optional[str] = None
    venue_city: Optional[str] = None
    performers: Optional[List[str]] = None
    overall_theme: Optional[str] = None
    atmosphere: Optional[str] = None
    atmosphere_tags: Optional[List[str]] = None
    poster_url: str
    vision_context: Optional[VisionContext] = None
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None
    is_multi_day: bool = False
    is_series_instance: bool = False
    series_name: Optional[str] = None
    is_rejected: bool = False
    rejection_reason: Optional[str] = None
    rejection_details: Optional[str] = None


class FilterOptions(BaseModel):
    """
    Filter options for event listing.
    
    Contains all unique values available for filtering events on the landing page.
    
    @type cities: List[str]
    @ivar cities: Unique city names from venue data
    
    @type event_types: List[str]
    @ivar event_types: Unique event types (music, art, activism, etc.)
    
    @type genres: List[str]
    @ivar genres: Unique genre hints from vision context
    
    @type venues: List[str]
    @ivar venues: Unique venue names
    """
    cities: List[str] = []
    event_types: List[str] = []
    genres: List[str] = []
    venues: List[str] = []
