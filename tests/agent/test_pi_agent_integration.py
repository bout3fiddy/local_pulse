from __future__ import annotations

import base64
import os
from uuid import uuid4

import pytest

from apps.agent.pipeline.pi_orchestrator import run_pi_agent
from apps.agent.search.overrides import SearchOverrides
from apps.agent.settings import AgenticGatewaySettings

_PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR4nGNgYAAAAAMA"
    "ASsJTYQAAAAASUVORK5CYII="
)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_pi_agent_end_to_end() -> None:
    if os.getenv("RUN_PI_AGENT_INTEGRATION") != "1":
        pytest.skip("Set RUN_PI_AGENT_INTEGRATION=1 to run paid pi-agent test.")
    if not os.getenv("OPENROUTER_LOCAL_AGENT_KEY"):
        pytest.skip("OPENROUTER_LOCAL_AGENT_KEY not set.")
    if not os.getenv("EXA_API_KEY"):
        pytest.skip("EXA_API_KEY not set.")

    settings = AgenticGatewaySettings(
        pi_provider="openrouter",
        pi_model="google/gemini-3-flash-preview",
    )

    result = await run_pi_agent(
        run_id=str(uuid4()),
        file_bytes=_PNG_1X1,
        filename="poster.png",
        content_type="image/png",
        metadata={
            "post_url": "https://www.instagram.com/p/example/",
            "account_handle": "localpulse_test",
            "caption_text": "",
            "hashtags": [],
            "mentions": [],
        },
        user_provided_urls=[],
        location_hint=None,
        venue_place_id=None,
        extra_context=None,
        ticketing_url=None,
        overrides=SearchOverrides(
            exa_num_results=3,
            exa_livecrawl="fallback",
        ),
        settings=settings,
    )

    assert isinstance(result.payload, dict)
    assert "user_provided_urls" in result.payload
    assert "ticketing_url" in result.payload
