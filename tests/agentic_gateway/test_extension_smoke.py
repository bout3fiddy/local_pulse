from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
import pytest
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEST_DIR = REPO_ROOT / "storage" / "posters" / "test"

load_dotenv()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_extension_ingest_smoke_manual() -> None:
    if os.getenv("RUN_EXTENSION_SMOKE") != "1":
        pytest.skip("Set RUN_EXTENSION_SMOKE=1 to run paid ingest smoke test.")
    if not os.getenv("OPENROUTER_LOCAL_AGENT_KEY"):
        pytest.skip("OPENROUTER_LOCAL_AGENT_KEY not set.")
    if not os.getenv("EXA_API_KEY"):
        pytest.skip("EXA_API_KEY not set.")

    base_url = os.getenv("AGENTIC_GATEWAY_BASE_URL", "http://localhost:8003").rstrip("/")
    auth_token = os.getenv("AGENTIC_TEST_AUTH_TOKEN")
    if not auth_token and os.getenv("AUTH_BYPASS", "false").lower() != "true":
        pytest.skip("Set AGENTIC_TEST_AUTH_TOKEN or enable AUTH_BYPASS for local smoke test.")

    test_dir = Path(os.getenv("AGENTIC_VISION_TEST_DIR", str(DEFAULT_TEST_DIR)))
    if not test_dir.exists():
        pytest.skip(f"Vision test dir not found: {test_dir}")

    image_path = next(
        (path for path in test_dir.iterdir() if path.suffix.lower() in {".png", ".jpg", ".jpeg"}),
        None,
    )
    if not image_path:
        pytest.skip(f"No test images found in {test_dir}")

    headers: dict[str, str] = {}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    metadata = {
        "post_url": "https://www.instagram.com/p/example/",
        "account_handle": "localpulse_test",
        "caption_text": "",
        "hashtags": [],
        "mentions": [],
    }

    form = {
        "mode": "agentic",
        "metadata": json.dumps(metadata),
    }

    async with httpx.AsyncClient(timeout=60) as client:
        try:
            await client.get(f"{base_url}/")
        except httpx.ConnectError:
            pytest.skip("Agentic gateway is not reachable. Start it before running smoke test.")

        with image_path.open("rb") as handle:
            files = {"file": (image_path.name, handle, "image/jpeg")}
            response = await client.post(
                f"{base_url}/api/agentic/ingest",
                data=form,
                files=files,
                headers=headers,
            )

        assert response.status_code == 200, response.text[:200]
        payload = response.json()
        run_id = payload.get("run_id")
        assert run_id, "run_id missing from ingest response"

        status_response = await client.get(
            f"{base_url}/api/agentic/runs/{run_id}",
            headers=headers,
        )
        assert status_response.status_code == 200, status_response.text[:200]
        status_payload = status_response.json()
        assert status_payload.get("status") in {"queued", "processing", "completed", "failed"}
