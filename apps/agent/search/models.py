"""Search context and candidate models for agentic ranking."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CandidateType = Literal["event", "ticketing", "entity"]


class SearchContext(BaseModel):
    """Normalized context hints used for search and ranking."""

    model_config = ConfigDict(extra="ignore")

    event_name: str | None = None
    venue_name: str | None = None
    city: str | None = None
    country: str | None = None
    event_date: str | None = None
    artists: list[str] = Field(default_factory=list)
    instagram_caption: str | None = None
    instagram_post_url: str | None = None
    caption_urls: list[str] = Field(default_factory=list)
    hashtags: list[str] = Field(default_factory=list)
    mentions: list[str] = Field(default_factory=list)
    tagged_accounts: list[str] = Field(default_factory=list)
    location_url: str | None = None


class SearchEvidence(BaseModel):
    """Evidence supporting a ranked candidate."""

    model_config = ConfigDict(extra="ignore")

    matched_fields: list[str] = Field(default_factory=list)
    domain: str | None = None
    highlights: list[str] = Field(default_factory=list)
    score_components: dict[str, float] = Field(default_factory=dict)
    confidence: float = 0.0
    low_confidence: bool = True
    notes: list[str] = Field(default_factory=list)

    @field_validator("matched_fields", "highlights", "notes", mode="before")
    @classmethod
    def _normalize_list_fields(cls, value: Any) -> Any:
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        return value

    @field_validator("score_components", mode="before")
    @classmethod
    def _normalize_score_components(cls, value: Any) -> Any:
        if value is None:
            return {}
        return value

    @field_validator("confidence", mode="before")
    @classmethod
    def _normalize_confidence(cls, value: Any) -> Any:
        if value is None:
            return 0.0
        return value

    @field_validator("low_confidence", mode="before")
    @classmethod
    def _normalize_low_confidence(cls, value: Any) -> Any:
        if value is None:
            return True
        return value


class SearchCandidate(BaseModel):
    """Ranked candidate result."""

    model_config = ConfigDict(extra="ignore")

    candidate_type: CandidateType
    url: str
    title: str | None = None
    domain: str | None = None
    published_at: str | None = None
    highlights: list[str] = Field(default_factory=list)
    score: float = 0.0
    evidence: SearchEvidence | None = None
    source: str | None = None

    @field_validator("highlights", mode="before")
    @classmethod
    def _normalize_highlights(cls, value: Any) -> Any:
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        return value

    @field_validator("score", mode="before")
    @classmethod
    def _normalize_score(cls, value: float | int | str | None) -> float:
        if value is None:
            return 0.0
        return float(value)
