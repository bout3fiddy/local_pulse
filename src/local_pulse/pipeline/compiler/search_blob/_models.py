"""Data models for search blob extraction."""

from dataclasses import dataclass, field
from typing import Any

from ._venue import VenueInfo


@dataclass
class SearchBlob:
    """Search blob data structure."""

    title: str | None = None
    date: str | None = None
    time: str | None = None
    price: str | None = None
    event_datetime: str | None = None
    event_datetimes: list[str] = field(default_factory=list)
    venue_name: str | None = None
    venue_address: str | None = None
    venue_city: str | None = None
    artists: list[str] = field(default_factory=list)
    participants: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    genre_tags: list[str] = field(default_factory=list)
    vibe_tags: list[str] = field(default_factory=list)
    style_tags: list[str] = field(default_factory=list)
    mood_tags: list[str] = field(default_factory=list)
    type_tags: list[str] = field(default_factory=list)
    event_type: str | None = None
    is_recurring: bool = False
    recurrence_pattern: str | None = None
    is_multi_day: bool = False
    ticketing_url: str | None = None
    full_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "title": self.title,
            "date": self.date,
            "time": self.time,
            "price": self.price,
            "event_datetime": self.event_datetime,
            "event_datetimes": self.event_datetimes,
            "venue_name": self.venue_name,
            "venue_address": self.venue_address,
            "venue_city": self.venue_city,
            "artists": self.artists,
            "participants": self.participants,
            "tags": self.tags,
            "genre_tags": self.genre_tags,
            "vibe_tags": self.vibe_tags,
            "style_tags": self.style_tags,
            "mood_tags": self.mood_tags,
            "type_tags": self.type_tags,
            "event_type": self.event_type,
            "is_recurring": self.is_recurring,
            "recurrence_pattern": self.recurrence_pattern,
            "is_multi_day": self.is_multi_day,
            "ticketing_url": self.ticketing_url,
            "full_text": self.full_text,
        }


@dataclass
class SearchBlobComponents:
    """Intermediate extraction components for SearchBlob assembly."""

    title: str | None
    date: str | None
    time: str | None
    price: str | None
    venue_info: VenueInfo
    venue_city: str | None
    artists: list[str]
    participants: list[str]
    tags: list[str]
    tag_groups: dict[str, list[str]]
    type_tags: list[str]
    event_type: str | None
    ticketing_url: str | None
    full_text: str
