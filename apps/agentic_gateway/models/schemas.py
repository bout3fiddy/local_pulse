from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ValidatePulseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pulse_script: str
    region: str | None = None


class ValidatePulseResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    errors: list[str] = Field(default_factory=list)
    sanitized_script: str | None = None
    search_blob: dict[str, Any] | None = None


class ScrapeUrlResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    excerpt: str
    extraction: dict[str, Any]


class PosterBundle(BaseModel):
    """Convenience dump for debugging/resume."""

    model_config = ConfigDict(extra="forbid")

    poster: dict[str, Any]
    poster_media: list[dict[str, Any]]
    vision_analysis: dict[str, Any] | None
    events: list[dict[str, Any]]
    entities: list[dict[str, Any]]
