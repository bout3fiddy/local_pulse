"""Unit tests for MCP read-tool schemas."""

import pytest
from pydantic import ValidationError

from local_pulse.mcp.tools.schemas import LinksOpenArgs, SearchEventsArgs


def test_search_events_timezone_requires_time_intent() -> None:
    with pytest.raises(ValidationError, match="timezone requires time_intent"):
        SearchEventsArgs(query="test", timezone="Europe/Amsterdam")


def test_search_events_rejects_invalid_timezone() -> None:
    with pytest.raises(ValidationError, match="Invalid timezone"):
        SearchEventsArgs(query="test", time_intent="today", timezone="Mars/Phobos")


def test_search_events_accepts_valid_timezone() -> None:
    args = SearchEventsArgs(query="test", time_intent="today", timezone="Europe/Amsterdam")
    assert args.timezone == "Europe/Amsterdam"


def test_links_open_rejects_unsafe_urls() -> None:
    with pytest.raises(ValidationError):
        LinksOpenArgs(url="http://127.0.0.1/internal")
