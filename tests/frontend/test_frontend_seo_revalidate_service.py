"""Tests for frontend SEO SSR revalidate notifications."""

from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from apps.frontend.services.seo_revalidate_service import (
    _submit_with_retries,
    notify_path_revalidated,
)


def _build_settings(
    *,
    enabled: bool = True,
    url: str = "https://seo.internal/api/revalidate",
    token: str = "token",
    timeout_seconds: float = 2.5,
    max_retries: int = 1,
) -> SimpleNamespace:
    return SimpleNamespace(
        seo_site_revalidate_enabled=enabled,
        seo_site_revalidate_url=url,
        seo_site_revalidate_token=token,
        seo_site_revalidate_timeout_seconds=timeout_seconds,
        seo_site_revalidate_max_retries=max_retries,
    )


@pytest.mark.asyncio
async def test_submit_with_retries_sends_path_and_bearer_token() -> None:
    fake_settings = _build_settings()
    fake_client = MagicMock()
    fake_response = MagicMock(status_code=200, text="ok")
    fake_client.post = AsyncMock(return_value=fake_response)
    fake_context = AsyncMock()
    fake_context.__aenter__.return_value = fake_client
    fake_context.__aexit__.return_value = None

    with (
        patch(
            "apps.frontend.services.seo_revalidate_service.get_settings",
            return_value=fake_settings,
        ),
        patch(
            "apps.frontend.services.seo_revalidate_service.httpx.AsyncClient",
            return_value=fake_context,
        ) as async_client_cls,
    ):
        await _submit_with_retries("/events/e/test-event--id/")

    async_client_cls.assert_called_once_with(timeout=fake_settings.seo_site_revalidate_timeout_seconds)
    fake_client.post.assert_awaited_once()
    called_args = fake_client.post.await_args.kwargs
    assert called_args["json"] == {"path": "/events/e/test-event--id/"}
    assert called_args["headers"]["Authorization"] == "Bearer token"


@pytest.mark.asyncio
async def test_notify_path_revalidated_schedules_task_when_enabled() -> None:
    fake_settings = _build_settings(enabled=True)
    submit_mock = AsyncMock()

    with (
        patch(
            "apps.frontend.services.seo_revalidate_service.get_settings",
            return_value=fake_settings,
        ),
        patch(
            "apps.frontend.services.seo_revalidate_service._submit_with_retries",
            submit_mock,
        ),
    ):
        notify_path_revalidated("/events/e/test-event--id/")
        await asyncio.sleep(0)

    submit_mock.assert_awaited_once_with("/events/e/test-event--id/")


@pytest.mark.asyncio
async def test_notify_path_revalidated_skips_when_disabled() -> None:
    fake_settings = _build_settings(enabled=False)
    submit_mock = AsyncMock()

    with (
        patch(
            "apps.frontend.services.seo_revalidate_service.get_settings",
            return_value=fake_settings,
        ),
        patch(
            "apps.frontend.services.seo_revalidate_service._submit_with_retries",
            submit_mock,
        ),
    ):
        notify_path_revalidated("/events/e/test-event--id/")
        await asyncio.sleep(0)

    submit_mock.assert_not_called()
