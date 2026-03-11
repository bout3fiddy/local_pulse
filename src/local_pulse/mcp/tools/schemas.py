"""Input schemas for the public read-only MCP tools."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from local_pulse.backend.time_utils import resolve_timezone_name
from local_pulse.shared.entity_limits import MAX_URL_LENGTH
from local_pulse.shared.url_validator import URLValidationError, validate_url_safe

RESEARCH_PAYLOAD_SCHEMA_VERSION = "1.0"


def _validate_safe_url(value: str) -> str:
    try:
        return validate_url_safe(value)
    except URLValidationError as exc:
        raise ValueError(str(exc)) from exc


class BaseToolArgs(BaseModel):
    """Base model for tool arguments."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CapabilitiesGetArgs(BaseToolArgs):
    """No-input args for capabilities tool."""


class SearchEventsArgs(BaseToolArgs):
    """Search events tool args."""

    query: str = Field(default="", max_length=200)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    time_intent: Literal["today", "weekend"] | None = None
    timezone: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=10, ge=1, le=25)
    cursor: int = Field(default=0, ge=0, le=200)

    @field_validator("timezone")
    @classmethod
    def _validate_timezone_requires_intent(cls, value: str | None, info: Any) -> str | None:
        if value and not info.data.get("time_intent"):
            raise ValueError("timezone requires time_intent")
        if value:
            resolve_timezone_name(value)
        return value


class EventSummaryArgs(BaseToolArgs):
    """Event summary lookup args."""

    poster_id: str = Field(..., min_length=8, max_length=64)


class EventDetailArgs(BaseToolArgs):
    """Event detail lookup args."""

    poster_id: str = Field(..., min_length=8, max_length=64)
    sections: list[
        Literal["event", "poster", "performers", "venue", "media", "pulse_script", "links"]
    ] = Field(default_factory=lambda: ["event", "links"])


class IngestGetDirectivesArgs(BaseToolArgs):
    """No-input args for ingest directives tool."""


class LinksOpenArgs(BaseToolArgs):
    """URL-open helper args."""

    url: str = Field(..., min_length=1, max_length=MAX_URL_LENGTH)

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        return _validate_safe_url(value)
