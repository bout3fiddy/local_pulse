from __future__ import annotations

import json
import os

import httpx
import pytest
from dotenv import load_dotenv

from apps.agent.prompts.vision_json_schema import (
    VISION_JSON_SCHEMA,
    VISION_JSON_SCHEMA_NAME,
)
from apps.agent.settings import AgenticGatewaySettings

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"

load_dotenv()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_openrouter_structured_outputs_manual() -> None:
    if os.getenv("RUN_OPENROUTER_STRUCTURED_OUTPUTS") != "1":
        pytest.skip("Set RUN_OPENROUTER_STRUCTURED_OUTPUTS=1 to run paid schema test.")

    settings = AgenticGatewaySettings(
        pi_provider="openrouter",
        pi_model=os.getenv("OPENROUTER_STRUCTURED_OUTPUTS_MODEL", "google/gemini-3-flash-preview"),
    )
    if not settings.openrouter_local_agent_key:
        pytest.skip("OPENROUTER_LOCAL_AGENT_KEY not set.")

    payload = {
        "model": settings.pi_model,
        "messages": [
            {
                "role": "user",
                "content": "Return a JSON object that matches the schema. "
                "Use empty strings or lists when data is unknown.",
            }
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": VISION_JSON_SCHEMA_NAME,
                "strict": True,
                "schema": VISION_JSON_SCHEMA,
            },
        },
        "max_tokens": 1200,
    }

    headers = {
        "Authorization": f"Bearer {settings.openrouter_local_agent_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(OPENROUTER_CHAT_URL, json=payload, headers=headers)

    assert response.status_code == 200, response.text[:200]
    data = response.json()
    content = data["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "".join(item.get("text", "") for item in content if isinstance(item, dict))
    assert isinstance(content, str)
    result = json.loads(content)
    assert isinstance(result, dict)
