"""EventDraftData — the canonical event JSON shape for the new publish path.

Both the CLI (``localpulse ingest event.json``) and the webapp ``CreateDraftPage``
form serialize their state into this exact shape and stash it on
``poster_drafts.event_data`` (JSONB). ``PublishService`` hydrates back into
this Pydantic model when the user clicks Publish.

The shape mirrors ``EditableEventFields`` in
``packages/lp-cli/src/lib/cli-read-types.ts`` so the existing CLI ``edit``
command and the new ``ingest`` command share one contract.

Design notes:
- ``event_datetime_ranges`` is the authoritative datetime input. We accept
  a list of ``(start, stop?)`` tuples — multi-day events are simply more
  rows. ``event_datetime`` and ``event_datetimes`` (legacy columns) get
  derived on insert for back-compat with the existing reader path.
- ``tags`` is a single free-entry array. The PublishService normalizes it
  via ``tag_normalizer.normalize_tags`` before writing.
- All "recommended" fields are optional at the schema layer — required
  fields are enforced in ``PublishService.publish`` so the same payload
  can also be saved as a partial draft.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Limits — match the frontend ``draftValidation.ts`` so error messages line up.
MAX_TITLE_LENGTH = 200
MAX_VENUE_NAME_LENGTH = 200
MAX_VENUE_CITY_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 1000
MAX_DESCRIPTION_PARAGRAPH_LENGTH = 4000
MAX_DESCRIPTION_PARAGRAPH_COUNT = 10
MAX_PERFORMERS_COUNT = 50
MAX_PERFORMER_LENGTH = 200
MAX_LINEUP_TEXT_LENGTH = 2000
MAX_EVENT_TYPE_LENGTH = 64
MAX_TICKETING_URL_LENGTH = 2000
MAX_DATETIME_RANGES = 50
MAX_EMBED_URLS = 3
MAX_EMBED_URL_LENGTH = 2000
MAX_ENTITIES_COUNT = 30
MAX_ENTITY_NAME_LENGTH = 300
MAX_ENTITY_DESCRIPTION_LENGTH = 2000
MAX_ENTITY_ROLE_LENGTH = 200
MAX_ENTITY_LINKS = 10
MAX_ENTITY_LINK_TYPE_LENGTH = 64
MAX_ENTITY_LINK_URL_LENGTH = 2000

EmbedPlatform = Literal["spotify", "soundcloud", "youtube"]


class DateRange(BaseModel):
    """One (start, stop?) tuple. Multi-day events are multiple ranges."""

    model_config = ConfigDict(extra="forbid")

    start: datetime
    stop: datetime | None = None

    @field_validator("stop")
    @classmethod
    def _validate_stop_after_start(cls, value: datetime | None, info: object) -> datetime | None:
        # Pydantic v2 passes a ValidationInfo object; we read the start
        # field via info.data, which is the raw input dict.
        if value is None:
            return None
        start = getattr(info, "data", {}).get("start")
        if isinstance(start, datetime) and value < start:
            raise ValueError("stop must not be earlier than start")
        return value


class Pricing(BaseModel):
    """Optional structured pricing for the event."""

    model_config = ConfigDict(extra="forbid")

    free: bool = False
    amount: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)


class EmbedUrl(BaseModel):
    """A single Spotify / YouTube / SoundCloud embed slot."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=MAX_EMBED_URL_LENGTH)
    platform: EmbedPlatform


class EntityLink(BaseModel):
    """Freeform-typed entity link; `type` is not an enum."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    type: str = Field(min_length=1, max_length=MAX_ENTITY_LINK_TYPE_LENGTH)
    url: str = Field(min_length=1, max_length=MAX_ENTITY_LINK_URL_LENGTH)


class EntityDraft(BaseModel):
    """A single user-supplied entity (person or place) associated with an event."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=MAX_ENTITY_NAME_LENGTH)
    entity_type: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=MAX_ENTITY_DESCRIPTION_LENGTH)
    event_role: str | None = Field(default=None, max_length=MAX_ENTITY_ROLE_LENGTH)
    links: list[EntityLink] = Field(default_factory=list, max_length=MAX_ENTITY_LINKS)


class EventDraftData(BaseModel):
    """Single source of truth for the event JSON the user submits."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
    event_datetime_ranges: list[DateRange] = Field(
        default_factory=list,
        max_length=MAX_DATETIME_RANGES,
    )

    venue_name: str = Field(min_length=1, max_length=MAX_VENUE_NAME_LENGTH)
    venue_city: str | None = Field(default=None, max_length=MAX_VENUE_CITY_LENGTH)

    event_type: str | None = Field(default=None, max_length=MAX_EVENT_TYPE_LENGTH)
    tags: list[str] = Field(default_factory=list, max_length=128)

    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)
    description_paragraphs: list[str] = Field(
        default_factory=list,
        max_length=MAX_DESCRIPTION_PARAGRAPH_COUNT,
    )

    performers: list[str] = Field(default_factory=list, max_length=MAX_PERFORMERS_COUNT)
    lineup_text: str | None = Field(default=None, max_length=MAX_LINEUP_TEXT_LENGTH)

    pricing: Pricing | None = None
    embed_urls: list[EmbedUrl] = Field(default_factory=list, max_length=MAX_EMBED_URLS)
    ticketing_url: str | None = Field(default=None, max_length=MAX_TICKETING_URL_LENGTH)

    entities: list[EntityDraft] = Field(default_factory=list, max_length=MAX_ENTITIES_COUNT)

    is_cancelled: bool = False
    is_sold_out: bool = False
    is_postponed: bool = False

    @field_validator("description_paragraphs")
    @classmethod
    def _validate_description_paragraphs(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for paragraph in value:
            if not isinstance(paragraph, str):
                raise ValueError("description_paragraphs must be a list of strings")
            if len(paragraph) > MAX_DESCRIPTION_PARAGRAPH_LENGTH:
                raise ValueError(
                    f"description paragraph exceeds {MAX_DESCRIPTION_PARAGRAPH_LENGTH} chars"
                )
            stripped = paragraph.strip()
            if stripped:
                cleaned.append(stripped)
        return cleaned

    @field_validator("performers")
    @classmethod
    def _validate_performers(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for performer in value:
            if not isinstance(performer, str):
                raise ValueError("performers must be a list of strings")
            stripped = performer.strip()
            if not stripped:
                continue
            if len(stripped) > MAX_PERFORMER_LENGTH:
                raise ValueError(f"performer exceeds {MAX_PERFORMER_LENGTH} chars")
            key = stripped.lower()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(stripped)
        return cleaned

    @field_validator("event_type")
    @classmethod
    def _normalize_event_type(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip().lower()
        return stripped or None

    def primary_start(self) -> datetime | None:
        """Convenience: first datetime range start, or None."""
        return self.event_datetime_ranges[0].start if self.event_datetime_ranges else None

    def all_starts(self) -> list[datetime]:
        """Flat list of every range start (legacy event_datetimes column shape)."""
        return [r.start for r in self.event_datetime_ranges]

    def safety_text_blob(self) -> str:
        """Concatenated user text used by the text safety moderator."""
        parts: list[str] = [self.title]
        if self.description:
            parts.append(self.description)
        for paragraph in self.description_paragraphs:
            parts.append(paragraph)
        for performer in self.performers:
            parts.append(performer)
        if self.lineup_text:
            parts.append(self.lineup_text)
        for tag in self.tags:
            parts.append(tag)
        if self.event_type:
            parts.append(self.event_type)
        for entity in self.entities:
            parts.append(entity.name)
            if entity.description:
                parts.append(entity.description)
        return "\n".join(parts)
