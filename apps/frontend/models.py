"""
Data models for frontend.

@summary: Pydantic models for type-safe data handling from PostgreSQL.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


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

    @type soundcloud: Optional[Any]
    @ivar soundcloud: SoundCloud data for musicians (JSONB - can be dict or string)
    """

    entity_id: Any  # Can be int or UUID
    name: str
    entity_type: str
    confidence: float | None = None
    is_musical: bool = False
    description: str | None = None  # Event-agnostic biography
    event_role: str | None = None  # Event-specific role
    social_media: Any | None = None  # JSONB can come as dict or string
    google_places: Any | None = None  # JSONB can come as dict or string
    spotify: Any | None = None  # JSONB can come as dict or string
    soundcloud: Any | None = None  # JSONB can come as dict or string
    google_kg: Any | None = None  # JSONB can come as dict or string
    enriched_at: datetime | None = None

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
    description: str | None = None
    schedule: list[str] | None = None
    event_datetime: datetime | None = None
    event_datetimes: list[datetime] | None = None
    location: str | None = None
    performers: list[str] | None = None
    pricing: Any | None = None  # Can be dict, list, or string
    event_page_url: str | None = None
    is_recurring: bool = False
    recurrence_pattern: str | None = None
    is_cancelled: bool = False
    is_sold_out: bool = False
    is_postponed: bool = False
    is_multi_day: bool = False
    is_series_instance: bool = False
    series_name: str | None = None

    class Config:
        arbitrary_types_allowed = True


class CuratorProfile(BaseModel):
    """
    Curator profile data for attribution UI.
    """

    curator_id: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None
    instagram_url: str | None = None
    website_url: str | None = None


class ArtistCredit(BaseModel):
    """
    Poster artist/illustrator credit.
    """

    name: str
    slug: str
    role: str | None = None
    instagram_url: str | None = None
    website_url: str | None = None


class PosterMedia(BaseModel):
    """
    Media item associated with a poster.
    """

    id: str
    poster_id: str
    media_type: str
    storage_path: str | None = None
    preview_path: str | None = None
    sort_order: int = 0
    is_primary: bool = False
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    media_url: str | None = None
    preview_url: str | None = None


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
    poster_text: str | None = None
    overall_theme: str | None = None
    visual_style: str | None = None
    atmosphere: str | None = None
    atmosphere_tags: list[str] | None = None
    target_audience: str | None = None
    audience_tags: list[str] | None = None
    website_url: str | None = None
    website_source: str | None = None
    user_provided_urls: list[str] | None = None
    ticketing_url: str | None = None
    vision_status: str | None = None
    vision_completed_at: datetime | None = None
    enriched_at: datetime | None = None
    uploaded_by: str | None = None
    compiled_pulse_script: str | None = None
    curator: CuratorProfile | None = None
    artist_credits: list[ArtistCredit] = Field(default_factory=list)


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

    @type poster_media: List[PosterMedia]
    @ivar poster_media: Media items attached to the poster
    """

    poster: Poster
    event: Event
    performers: list[Entity]
    venue: Entity | None = None
    poster_url: str
    poster_media: list[PosterMedia] = Field(default_factory=list)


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

    @type venue_maps_url: Optional[str]
    @ivar venue_maps_url: Google Maps link for the venue (place_id based)

    @type performers: Optional[List[str]]
    @ivar performers: Performer names

    @type genres: Optional[List[str]]
    @ivar genres: Genre tags extracted from pulse script

    @type pricing: Optional[dict]
    @ivar pricing: Pricing summary (amount/min/max/currency/free)

    @type overall_theme: Optional[str]
    @ivar overall_theme: Theme description

    @type atmosphere_tags: Optional[List[str]]
    @ivar atmosphere_tags: Atmosphere tags

    @type event_type: Optional[str]
    @ivar event_type: Event type derived from pulse script tags

    @type poster_url: str
    @ivar poster_url: Signed GCS URL

    @type poster_media: List[PosterMedia]
    @ivar poster_media: Media items attached to the poster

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
    schedule: list[str] | None = None
    event_datetime: datetime | None = None
    event_datetimes: list[datetime] | None = None
    location: str | None = None
    venue_name: str | None = None
    venue_city: str | None = None
    venue_maps_url: str | None = None
    performers: list[str] | None = None
    genres: list[str] | None = None
    pricing: dict[str, Any] | None = None
    overall_theme: str | None = None
    atmosphere: str | None = None
    atmosphere_tags: list[str] | None = None
    event_type: str | None = None
    poster_url: str
    poster_media: list[PosterMedia] = Field(default_factory=list)
    is_recurring: bool = False
    recurrence_pattern: str | None = None
    is_multi_day: bool = False
    is_series_instance: bool = False
    series_name: str | None = None
    is_rejected: bool = False
    rejection_reason: str | None = None
    rejection_details: str | None = None
