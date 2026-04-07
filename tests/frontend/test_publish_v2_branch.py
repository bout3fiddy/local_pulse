"""Tests for the Phase 1 publish_v2 branch in draft_routes.

These confirm the route correctly delegates to ``PublishService`` when the
``publish_v2_enabled`` flag is on, while leaving the legacy path unchanged
when it is off.
"""

import os
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.ingestion.core.publish_service import (
    DraftNotFoundError,
    PublishResult,
    SafetyRejectedError,
)
from local_pulse.public_runtime.api.draft_routes import publish_draft

USER_EMAIL = "user@example.com"
USER_ID = "user-1"


def _user() -> dict[str, str]:
    return {"email": USER_EMAIL, "id": USER_ID}


@pytest.mark.asyncio
async def test_publish_draft_returns_legacy_payload_when_flag_off() -> None:
    """When the v2 flag is off, we keep using the existing pipeline-based path."""
    draft_id = uuid4()
    poster_id = "poster-legacy"
    conn = AsyncMock()
    conn.fetchrow.return_value = {
        "id": draft_id,
        "status": "ready",
        "metadata": {"poster_id": poster_id},
    }

    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context

    with (
        patch("local_pulse.public_runtime.api.draft_routes.settings.publish_v2_enabled", False),
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", pool),
    ):
        result = await publish_draft(draft_id=draft_id, user=_user())

    assert result == {"status": "published", "poster_id": poster_id}


@pytest.mark.asyncio
async def test_publish_draft_calls_publish_service_when_flag_on() -> None:
    """When the v2 flag is on, the route delegates to PublishService."""
    draft_id = uuid4()
    fake_result = PublishResult(
        poster_id="poster-v2",
        event_url="/events/utrecht/e/jazz-night--poster-v2/",
        is_duplicate=False,
    )

    fake_service = MagicMock()
    fake_service.publish = AsyncMock(return_value=fake_result)

    with (
        patch("local_pulse.public_runtime.api.draft_routes.settings.publish_v2_enabled", True),
        patch(
            "local_pulse.public_runtime.api.draft_routes.PublishService",
            return_value=fake_service,
        ),
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", MagicMock()),
    ):
        result = await publish_draft(draft_id=draft_id, user=_user())

    fake_service.publish.assert_awaited_once_with(
        draft_id=draft_id, user_email=USER_EMAIL
    )
    assert result == {
        "status": "published",
        "poster_id": "poster-v2",
        "event_url": "/events/utrecht/e/jazz-night--poster-v2/",
        "is_duplicate": False,
    }


@pytest.mark.asyncio
async def test_publish_draft_v2_returns_404_when_draft_missing() -> None:
    draft_id = uuid4()
    fake_service = MagicMock()
    fake_service.publish = AsyncMock(
        side_effect=DraftNotFoundError("Draft not found"),
    )

    with (
        patch("local_pulse.public_runtime.api.draft_routes.settings.publish_v2_enabled", True),
        patch(
            "local_pulse.public_runtime.api.draft_routes.PublishService",
            return_value=fake_service,
        ),
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", MagicMock()),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await publish_draft(draft_id=draft_id, user=_user())

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail["error"] == "draft_not_found"


@pytest.mark.asyncio
async def test_publish_draft_v2_returns_400_when_safety_rejects() -> None:
    draft_id = uuid4()
    fake_service = MagicMock()
    fake_service.publish = AsyncMock(
        side_effect=SafetyRejectedError(
            "Event text failed safety moderation",
            details={"field": "text", "reason": "hate_speech", "explanation": "slurs"},
        ),
    )

    with (
        patch("local_pulse.public_runtime.api.draft_routes.settings.publish_v2_enabled", True),
        patch(
            "local_pulse.public_runtime.api.draft_routes.PublishService",
            return_value=fake_service,
        ),
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", MagicMock()),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await publish_draft(draft_id=draft_id, user=_user())

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["error"] == "safety_rejected"
    assert exc_info.value.detail["details"]["field"] == "text"
