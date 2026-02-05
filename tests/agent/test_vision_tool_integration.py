from __future__ import annotations

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

from apps.agent.pipeline.vision_tool import run_vision_analysis
from apps.agent.settings import AgenticGatewaySettings

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEST_DIR = REPO_ROOT / "storage" / "posters" / "test"

# Load .env so local keys are picked up when running manual integration tests.
load_dotenv()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_agentic_vision_tool_with_local_image() -> None:
    if os.getenv("RUN_AGENTIC_VISION_INTEGRATION") != "1":
        pytest.skip("Set RUN_AGENTIC_VISION_INTEGRATION=1 to run paid vision test.")
    if not os.getenv("OPENROUTER_LOCAL_AGENT_KEY"):
        pytest.skip("OPENROUTER_LOCAL_AGENT_KEY not set.")

    test_dir = Path(os.getenv("AGENTIC_VISION_TEST_DIR", str(DEFAULT_TEST_DIR)))
    if not test_dir.exists():
        pytest.skip(f"Vision test dir not found: {test_dir}")

    image_path = next(
        (path for path in test_dir.iterdir() if path.suffix.lower() in {".png", ".jpg", ".jpeg"}),
        None,
    )
    if not image_path:
        pytest.skip(f"No test images found in {test_dir}")

    settings = AgenticGatewaySettings(
        pi_provider="openrouter",
        pi_model=os.getenv("OPENROUTER_VISION_MODEL", "google/gemini-3-flash-preview"),
    )

    result = await run_vision_analysis(
        image_path=str(image_path),
        context_doc="",
        location_hint=None,
        extra_context=None,
        existing_event_types=None,
        max_tokens=1200,
        poster_id=None,
        run_id=None,
        stage="integration_test",
        settings=settings,
    )

    assert result.success is True
    assert isinstance(result.vision_result, dict)
