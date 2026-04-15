"""Tests for publish route calling PublishService."""

import os
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.ingestion.core.publish_service import (
    DraftNotFoundError,
    PublishResult,
)
from local_pulse.public_runtime.api.draft_routes import publish_draft

USER_EMAIL = "user@example.com"
USER_ID = "user-1"


def _user() -> dict[str, str]:
    return {"email": USER_EMAIL, "id": USER_ID}


@pytest.mark.asyncio
async def test_publish_draft_calls_publish_service() -> None:
    """The route delegates to PublishService."""
    draft_id = uuid4()
    fake_result = PublishResult(
        poster_id="poster-v2",
        event_url="/events/utrecht/e/jazz-night--poster-v2/",
        is_duplicate=False,
    )

    fake_service = MagicMock()
    fake_service.publish = AsyncMock(return_value=fake_result)

    with (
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
async def test_publish_draft_returns_404_when_draft_missing() -> None:
    draft_id = uuid4()
    fake_service = MagicMock()
    fake_service.publish = AsyncMock(
        side_effect=DraftNotFoundError("Draft not found"),
    )

    with (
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
