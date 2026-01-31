"""Search context and candidate models for agentic ranking."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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
    hashtags: list[str] = Field(default_factory=list)
    mentions: list[str] = Field(default_factory=list)
    tagged_accounts: list[str] = Field(default_factory=list)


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
