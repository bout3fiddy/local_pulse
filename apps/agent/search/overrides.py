"""Per-run search overrides for agentic runs."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, field_validator

from apps.agent.settings import AgenticGatewaySettings, ExaLivecrawlMode, ExaSearchType


class SearchOverrides(BaseModel):
    """Optional overrides for Exa search/contents configuration."""

    model_config = ConfigDict(extra="ignore")

    exa_search_type: ExaSearchType | None = None
    exa_num_results: int | None = None
    exa_user_location: str | None = None
    exa_highlight_sentences: int | None = None
    exa_highlights_per_url: int | None = None
    exa_livecrawl: ExaLivecrawlMode | None = None
    exa_livecrawl_timeout_ms: int | None = None
    exa_text_max_chars: int | None = None
    exa_contents_subpages: int | None = None
    exa_contents_subpage_target: list[str] | None = None
    exa_contents_include_summary: bool | None = None

    @field_validator(
        "exa_num_results",
        "exa_highlight_sentences",
        "exa_highlights_per_url",
        "exa_livecrawl_timeout_ms",
        "exa_text_max_chars",
    )
    @classmethod
    def _validate_positive_ints(cls, value: int | None) -> int | None:
        if value is None:
            return value
        if value < 1:
            raise ValueError("Override values must be >= 1")
        return value

    @field_validator("exa_contents_subpages")
    @classmethod
    def _validate_contents_subpages(cls, value: int | None) -> int | None:
        if value is None:
            return value
        if value < 0:
            raise ValueError("Override values must be >= 0")
        return value

    @field_validator("exa_user_location")
    @classmethod
    def _validate_user_location(cls, value: str | None) -> str | None:
        if value is None:
            return value
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("User location override must be non-empty")
        return trimmed

    @field_validator("exa_contents_subpage_target")
    @classmethod
    def _validate_subpage_target(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        cleaned = [item.strip() for item in value if item and item.strip()]
        return cleaned or None


@dataclass(frozen=True)
class ResolvedSearchConfig:
    search_type: ExaSearchType
    num_results: int
    user_location: str | None
    highlight_sentences: int
    highlights_per_url: int
    livecrawl: ExaLivecrawlMode
    livecrawl_timeout_ms: int
    text_max_chars: int
    contents_subpages: int
    contents_subpage_target: list[str]
    contents_include_summary: bool


def resolve_overrides(
    settings: AgenticGatewaySettings,
    overrides: SearchOverrides | None,
) -> ResolvedSearchConfig:
    resolved = overrides or SearchOverrides()
    return ResolvedSearchConfig(
        search_type=resolved.exa_search_type or settings.exa_search_type,
        num_results=resolved.exa_num_results or settings.exa_num_results,
        user_location=resolved.exa_user_location or settings.exa_user_location,
        highlight_sentences=resolved.exa_highlight_sentences or settings.exa_highlight_sentences,
        highlights_per_url=resolved.exa_highlights_per_url or settings.exa_highlights_per_url,
        livecrawl=resolved.exa_livecrawl or settings.exa_livecrawl,
        livecrawl_timeout_ms=resolved.exa_livecrawl_timeout_ms or settings.exa_livecrawl_timeout_ms,
        text_max_chars=resolved.exa_text_max_chars or settings.exa_text_max_chars,
        contents_subpages=resolved.exa_contents_subpages
        if resolved.exa_contents_subpages is not None
        else settings.exa_contents_subpages,
        contents_subpage_target=list(
            resolved.exa_contents_subpage_target or settings.exa_contents_subpage_target
        ),
        contents_include_summary=resolved.exa_contents_include_summary
        if resolved.exa_contents_include_summary is not None
        else settings.exa_contents_include_summary,
    )


__all__ = ["ResolvedSearchConfig", "SearchOverrides", "resolve_overrides"]
