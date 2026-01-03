"""Tests for frontend draft endpoints."""

from __future__ import annotations

import io
from uuid import uuid4
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import UploadFile

from apps.frontend.api.draft_routes import (
    DraftRequest,
    create_draft,
    delete_draft,
    list_drafts,
    update_draft,
    upload_draft_image,
)
from apps.shared.constants import DRAFTS_BUCKET_NAME, DRAFTS_PAGE_LIMIT


def _build_pool(conn: Any) -> MagicMock:
    pool = MagicMock()
    pool.acquire.return_value = AsyncMock(
        __aenter__=AsyncMock(return_value=conn),
        __aexit__=AsyncMock(),
    )
    return pool


@pytest.mark.asyncio
async def test_list_drafts_scopes_to_user() -> None:
    conn = AsyncMock()
    conn.fetch.return_value = [
        {
            "id": "draft-1",
            "user_email": "user@example.com",
            "image_storage_path": None,
            "urls": [],
            "ticket_url": None,
            "location_hint": None,
            "extra_context": None,
            "created_at": "2025-01-01",
            "updated_at": "2025-01-01",
        }
    ]

    with patch("apps.frontend.api.draft_routes.db.pool", _build_pool(conn)):
        result = await list_drafts(user={"email": "user@example.com", "id": "user-1"})

    assert isinstance(result, list)
    assert result[0]["user_email"] == "user@example.com"
    args = conn.fetch.await_args.args
    assert "user@example.com" in args
    assert DRAFTS_PAGE_LIMIT in args


@pytest.mark.asyncio
async def test_create_draft_inserts_user_email() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = {
        "id": str(uuid4()),
        "user_email": "user@example.com",
        "image_storage_path": None,
        "urls": [],
        "ticket_url": None,
        "location_hint": None,
        "extra_context": None,
        "created_at": "2025-01-01",
        "updated_at": "2025-01-01",
    }

    with patch("apps.frontend.api.draft_routes.db.pool", _build_pool(conn)):
        result = await create_draft(
            request=DraftRequest(urls=["https://example.com"]),
            user={"email": "user@example.com", "id": "user-1"},
        )

    assert result["user_email"] == "user@example.com"
    assert conn.fetchrow.await_args is not None


@pytest.mark.asyncio
async def test_delete_draft_removes_storage_object() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = {"image_storage_path": "user-1/abc.jpg"}
    draft_id = uuid4()

    with (
        patch("apps.frontend.api.draft_routes.db.pool", _build_pool(conn)),
        patch("apps.frontend.api.draft_routes.delete_storage_object", new=AsyncMock()) as mock_delete,
    ):
        result = await delete_draft(
            draft_id=draft_id,
            user={"email": "user@example.com", "id": "user-1"},
        )

    assert result["status"] == "success"
    mock_delete.assert_awaited_once_with(DRAFTS_BUCKET_NAME, "user-1/abc.jpg")


@pytest.mark.asyncio
async def test_upload_draft_image_uploads_and_returns_path() -> None:
    file = UploadFile(filename="../evil.png", file=io.BytesIO(b"fake"))

    with (
        patch(
            "apps.frontend.api.draft_routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch("apps.frontend.api.draft_routes.upload_storage_object", new=AsyncMock()) as mock_upload,
    ):
        result = await upload_draft_image(
            file=file,
            user={"email": "user@example.com", "id": "user-1"},
        )

    image_path = result["image_storage_path"]
    assert image_path.startswith("user-1/")
    assert image_path.endswith(".png")
    mock_upload.assert_awaited()


@pytest.mark.asyncio
async def test_update_draft_updates_fields() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetchrow.return_value = {
        "id": str(draft_id),
        "user_email": "user@example.com",
        "image_storage_path": None,
        "urls": ["https://example.com"],
        "ticket_url": None,
        "location_hint": "Paris",
        "extra_context": None,
        "created_at": "2025-01-01",
        "updated_at": "2025-01-01",
    }

    with patch("apps.frontend.api.draft_routes.db.pool", _build_pool(conn)):
        result = await update_draft(
            draft_id=draft_id,
            request=DraftRequest(location_hint="Paris"),
            user={"email": "user@example.com", "id": "user-1"},
        )

    assert result["location_hint"] == "Paris"
    assert conn.fetchrow.await_args is not None
