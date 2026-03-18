"""
Structured output models for the copywriter agent.

These Pydantic models define the JSON schema that the LLM must conform to
when generating structured event copy. The copywriter agent parses LLM
output into these models, then stores the data in typed database columns.
"""

from typing import Literal

from pydantic import BaseModel, Field


class EmbedUrl(BaseModel):
    """A media embed URL (Spotify, SoundCloud, YouTube)."""

    url: str
    platform: Literal["spotify", "soundcloud", "youtube"]
    context: str | None = None  # "headliner", "support", etc.


class EntityUrl(BaseModel):
    """A curated display link for an entity."""

    type: str  # "bandcamp", "spotify", "soundcloud", "website", "instagram", etc.
    url: str


class CopywriterEntity(BaseModel):
    """Structured entity output from the copywriter."""

    name: str
    entity_type: str
    description: str = Field(default="")  # entity bio (can contain inline markdown)
    genre_tags: list[str] = Field(default_factory=list)
    origin: str | None = None
    urls: list[EntityUrl] = Field(default_factory=list)
    embed_urls: list[EmbedUrl] = Field(default_factory=list)


class CopywriterEvent(BaseModel):
    """Structured event output from the copywriter."""

    title: str
    description: str = Field(default="")  # hook paragraph (hero text)
    description_paragraphs: list[str] = Field(default_factory=list)
    genre_tags: list[str] = Field(default_factory=list)
    vibe_tags: list[str] = Field(default_factory=list)
    type_tags: list[str] = Field(default_factory=list)
    lineup_text: str | None = None
    embed_urls: list[EmbedUrl] = Field(default_factory=list)


class CopywriterOutput(BaseModel):
    """Complete structured output from the copywriter agent."""

    event: CopywriterEvent
    entities: list[CopywriterEntity] = Field(default_factory=list)
