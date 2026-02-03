from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from apps.agent.pipeline.agentic_input_service import collect_agentic_inputs
from apps.agent.search.exa_client import ExaSearchResult
from apps.agent.search.models import SearchContext
from apps.agent.search.overrides import SearchOverrides
from apps.agent.util.run_artifacts import run_root
from apps.shared import url_validator


class _StubResponse:
    def __init__(self, results: list[dict[str, Any]]):
        self.results = results


@pytest.mark.asyncio
async def test_collect_agentic_inputs_selects_best_candidates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["93.184.216.34"])
    calls: list[dict[str, Any]] = []

    async def _search_fn(query: str, **kwargs: Any) -> _StubResponse:
        calls.append({"query": query, "overrides": kwargs.get("overrides")})
        if "tickets" in query:
            return _StubResponse(
                [
                    ExaSearchResult(
                        url="https://ticketswap.com/event/dance-night",
                        title="Dance Night Tickets",
                        highlights=["Tickets for Dance Night"],
                    )
                ]
            )
        return _StubResponse(
            [
                ExaSearchResult(
                    url="https://eventbrite.com/e/dance-night",
                    title="Dance Night - Eventbrite",
                    highlights=["Dance Night Amsterdam"],
                ),
                ExaSearchResult(
                    url="https://paradiso.nl/events/dance-night",
                    title="Dance Night at Paradiso",
                    highlights=["Paradiso Amsterdam"],
                ),
                ExaSearchResult(
                    url="https://artist.example.com",
                    title="Artist Official Site",
                    highlights=["Artist bio"],
                ),
            ]
        )

    async def _scrape_fn(urls: list[str], **kwargs: Any) -> dict[str, Any]:
        _ = kwargs
        return {
            "summary": "scraped",
            "structured_content": "content",
            "urls": urls,
            "used_llm": False,
        }

    overrides = SearchOverrides(exa_num_results=3)
    run_id = "test-agentic-input"

    result = await collect_agentic_inputs(
        context=SearchContext(
            event_name="Dance Night",
            venue_name="Paradiso",
            city="Amsterdam",
            instagram_caption="Join us",
            hashtags=["#dance"],
        ),
        overrides=overrides,
        run_id=run_id,
        search_fn=_search_fn,
        scrape_fn=_scrape_fn,
    )

    assert result.payload["ticketing_url"] == "https://ticketswap.com/event/dance-night"
    assert "https://paradiso.nl/events/dance-night" in result.payload["user_provided_urls"]
    assert any(call["overrides"] == overrides for call in calls)

    run_dir = run_root() / run_id
    assert (run_dir / "inputs.json").exists()
    events_path = run_dir / "events.jsonl"
    assert events_path.exists()
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
    assert any(event.get("type") == "agentic_inputs_compiled" for event in events)

    for file in run_dir.iterdir():
        file.unlink()
    run_dir.rmdir()
    if run_root().exists() and not any(run_root().iterdir()):
        run_root().rmdir()


@pytest.mark.asyncio
async def test_collect_agentic_inputs_runs_searches_concurrently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["93.184.216.34"])

    required_stages = {"search_event", "search_ticketing", "search_entity"}
    seen_stages: set[str] = set()
    gate = asyncio.Event()
    lock = asyncio.Lock()

    async def _search_fn(query: str, **kwargs: Any) -> _StubResponse:
        _ = query
        stage = kwargs.get("stage")
        async with lock:
            if isinstance(stage, str):
                seen_stages.add(stage)
            if required_stages.issubset(seen_stages):
                gate.set()
        await asyncio.wait_for(gate.wait(), timeout=1.0)
        return _StubResponse(
            [
                ExaSearchResult(
                    url=f"https://example.com/{stage or 'event'}",
                    title="Example",
                    highlights=["Example highlight"],
                )
            ]
        )

    async def _scrape_fn(urls: list[str], **kwargs: Any) -> dict[str, Any]:
        _ = kwargs
        return {
            "summary": "scraped",
            "structured_content": "content",
            "urls": urls,
            "used_llm": False,
        }

    await collect_agentic_inputs(
        context=SearchContext(
            event_name="Test Event",
            venue_name="Test Venue",
            city="Austin",
            event_date="2026-02-03",
            artists=["Test Artist"],
            instagram_caption="Join us",
        ),
        search_fn=_search_fn,
        scrape_fn=_scrape_fn,
    )

    assert required_stages.issubset(seen_stages)
