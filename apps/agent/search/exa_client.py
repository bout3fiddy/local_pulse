"""Exa Search + Contents API client (async)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field

from apps.agent.search.metrics import (
    estimate_contents_units,
    estimate_search_units,
    record_search_metrics,
)
from apps.agent.search.overrides import SearchOverrides, resolve_overrides
from apps.agent.settings import (
    AgenticGatewaySettings,
    ExaLivecrawlMode,
    ExaSearchType,
    get_agentic_settings,
)
from apps.shared.http_client import async_http_client, handle_http_error


class ExaSearchResult(BaseModel):
    """Minimal Exa search result model (extra fields allowed)."""

    model_config = ConfigDict(extra="allow")

    url: str
    title: str | None = None
    published_date: str | None = Field(default=None, validation_alias="publishedDate")
    author: str | None = None
    highlights: list[str] | None = None
    text: str | None = None
    score: float | None = None
    id: str | None = None


class ExaSearchResponse(BaseModel):
    """Exa search response model (extra fields allowed)."""

    model_config = ConfigDict(extra="allow")

    results: list[ExaSearchResult] = Field(default_factory=list)


class ExaContentsResult(BaseModel):
    """Exa contents result model (extra fields allowed)."""

    model_config = ConfigDict(extra="allow")

    url: str | None = None
    id: str | None = None
    text: str | None = None
    highlights: list[str] | None = None
    summary: str | None = None


class ExaContentsStatus(BaseModel):
    """Per-URL status from Exa Contents."""

    model_config = ConfigDict(extra="allow")

    url: str | None = None
    id: str | None = None
    status: str | None = None
    error: dict[str, Any] | None = None


class ExaContentsResponse(BaseModel):
    """Exa contents response model (extra fields allowed)."""

    model_config = ConfigDict(extra="allow")

    results: list[ExaContentsResult] = Field(default_factory=list)
    statuses: list[ExaContentsStatus] = Field(default_factory=list)


@dataclass(frozen=True)
class ExaHighlightConfig:
    num_sentences: int
    highlights_per_url: int
    query: str | None = None


def _build_headers(api_key: str) -> dict[str, str]:
    return {"x-api-key": api_key}


def build_search_payload(
    query: str,
    *,
    settings: AgenticGatewaySettings,
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
    num_results: int | None = None,
    search_type: ExaSearchType | None = None,
    user_location: str | None = None,
    highlights: ExaHighlightConfig | None = None,
    include_text: bool = False,
    text_max_chars: int | None = None,
    start_published_date: str | None = None,
    category: str | None = None,
    livecrawl: ExaLivecrawlMode | None = None,
    livecrawl_timeout_ms: int | None = None,
) -> dict[str, Any]:
    """Build Exa search payload with highlights/text at the top level."""

    if not query or not query.strip():
        raise ValueError("query must be a non-empty string")

    payload: dict[str, Any] = {
        "query": query.strip(),
        "type": search_type or settings.exa_search_type,
        "numResults": num_results or settings.exa_num_results,
    }

    resolved_user_location = user_location or settings.exa_user_location
    if resolved_user_location:
        payload["userLocation"] = resolved_user_location

    if include_domains:
        payload["includeDomains"] = include_domains
    if exclude_domains:
        payload["excludeDomains"] = exclude_domains
    if start_published_date:
        payload["startPublishedDate"] = start_published_date
    if category:
        payload["category"] = category

    if include_text:
        payload["text"] = {"maxCharacters": text_max_chars or settings.exa_text_max_chars}
    if highlights:
        payload["highlights"] = {
            "numSentences": highlights.num_sentences,
            "highlightsPerUrl": highlights.highlights_per_url,
        }
        if highlights.query:
            payload["highlights"]["query"] = highlights.query

    if livecrawl:
        payload["livecrawl"] = livecrawl
    if livecrawl_timeout_ms is not None:
        payload["livecrawlTimeout"] = livecrawl_timeout_ms

    return payload


def build_contents_payload(
    urls: list[str],
    *,
    settings: AgenticGatewaySettings,
    highlights: ExaHighlightConfig | None = None,
    include_text: bool = False,
    text_max_chars: int | None = None,
    include_summary: bool = False,
    livecrawl: ExaLivecrawlMode | None = None,
    livecrawl_timeout_ms: int | None = None,
    subpages: int | None = None,
    subpage_target: list[str] | None = None,
) -> dict[str, Any]:
    """Build Exa contents payload."""

    if not urls:
        raise ValueError("urls must be a non-empty list")

    payload: dict[str, Any] = {"ids": urls}

    if include_text:
        payload["text"] = {"maxCharacters": text_max_chars or settings.exa_text_max_chars}
    if highlights:
        payload["highlights"] = {
            "numSentences": highlights.num_sentences,
            "highlightsPerUrl": highlights.highlights_per_url,
        }
        if highlights.query:
            payload["highlights"]["query"] = highlights.query
    if include_summary:
        payload["summary"] = {"query": "Extract key event details"}

    if livecrawl:
        payload["livecrawl"] = livecrawl
    if livecrawl_timeout_ms is not None:
        payload["livecrawlTimeout"] = livecrawl_timeout_ms
    if subpages is not None:
        payload["subpages"] = subpages
    if subpage_target:
        payload["subpageTarget"] = subpage_target

    return payload


async def exa_search(
    query: str,
    *,
    settings: AgenticGatewaySettings | None = None,
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
    highlights_query: str | None = None,
    include_text: bool = False,
    run_id: str | None = None,
    stage: str | None = None,
    overrides: SearchOverrides | None = None,
) -> ExaSearchResponse:
    """Perform an Exa search request."""

    resolved = settings or get_agentic_settings()
    if not resolved.exa_api_key:
        raise ValueError("EXA_API_KEY is required for search")

    resolved_overrides = resolve_overrides(resolved, overrides)
    highlights = ExaHighlightConfig(
        num_sentences=resolved_overrides.highlight_sentences,
        highlights_per_url=resolved_overrides.highlights_per_url,
        query=highlights_query,
    )

    payload = build_search_payload(
        query,
        settings=resolved,
        include_domains=include_domains,
        exclude_domains=exclude_domains,
        num_results=resolved_overrides.num_results,
        search_type=resolved_overrides.search_type,
        user_location=resolved_overrides.user_location,
        highlights=highlights,
        include_text=include_text,
        text_max_chars=resolved_overrides.text_max_chars,
        livecrawl=resolved_overrides.livecrawl,
        livecrawl_timeout_ms=resolved_overrides.livecrawl_timeout_ms,
    )

    url = f"{resolved.exa_base_url.rstrip('/')}/search"
    headers = _build_headers(resolved.exa_api_key)

    try:
        async with async_http_client(timeout=resolved.exa_timeout_seconds) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "Exa search", {"query": query})
        raise

    await record_search_metrics(
        run_id=run_id,
        operation="search",
        units=estimate_search_units(num_results=payload.get("numResults", 0)),
        settings=resolved,
        stage=stage,
        payload={
            "query_preview": query.strip()[:160],
            "num_results": payload.get("numResults"),
            "user_location": payload.get("userLocation"),
            "livecrawl": payload.get("livecrawl"),
        },
    )

    return ExaSearchResponse.model_validate(data)


async def exa_get_contents(
    urls: list[str],
    *,
    settings: AgenticGatewaySettings | None = None,
    highlights_query: str | None = None,
    include_text: bool = False,
    run_id: str | None = None,
    stage: str | None = None,
    overrides: SearchOverrides | None = None,
) -> ExaContentsResponse:
    """Fetch Exa contents for a list of URLs."""

    resolved = settings or get_agentic_settings()
    if not resolved.exa_api_key:
        raise ValueError("EXA_API_KEY is required for contents")

    resolved_overrides = resolve_overrides(resolved, overrides)
    highlights = ExaHighlightConfig(
        num_sentences=resolved_overrides.highlight_sentences,
        highlights_per_url=resolved_overrides.highlights_per_url,
        query=highlights_query,
    )

    payload = build_contents_payload(
        urls,
        settings=resolved,
        highlights=highlights,
        include_text=include_text,
        text_max_chars=resolved_overrides.text_max_chars,
        include_summary=resolved_overrides.contents_include_summary,
        livecrawl=resolved_overrides.livecrawl,
        livecrawl_timeout_ms=resolved_overrides.livecrawl_timeout_ms,
        subpages=resolved_overrides.contents_subpages,
        subpage_target=resolved_overrides.contents_subpage_target,
    )

    url = f"{resolved.exa_base_url.rstrip('/')}/contents"
    headers = _build_headers(resolved.exa_api_key)

    try:
        async with async_http_client(timeout=resolved.exa_timeout_seconds) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "Exa contents", {"urls": urls})
        raise

    await record_search_metrics(
        run_id=run_id,
        operation="contents",
        units=estimate_contents_units(
            url_count=len(payload.get("ids", [])),
            subpages=payload.get("subpages"),
        ),
        settings=resolved,
        stage=stage,
        payload={
            "urls_count": len(payload.get("ids", [])),
            "subpages": payload.get("subpages"),
            "livecrawl": payload.get("livecrawl"),
        },
    )

    return ExaContentsResponse.model_validate(data)


__all__ = [
    "ExaContentsResponse",
    "ExaContentsResult",
    "ExaContentsStatus",
    "ExaSearchResponse",
    "ExaSearchResult",
    "build_contents_payload",
    "build_search_payload",
    "exa_get_contents",
    "exa_search",
]
