"""Tests for frontend draft endpoints."""


import io
import json
import os
from http import HTTPStatus
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime.api.draft_routes import (
    DraftMediaSyncRequest,
    DraftRequest,
    create_draft,
    delete_draft,
    delete_draft_media,
    get_draft,
    get_draft_image_url,
    list_draft_media,
    list_drafts,
    sync_draft_media,
    update_draft,
    upload_draft_image,
    upload_draft_media,
)
from local_pulse.public_runtime.services.draft_service import (
    build_draft_update_fields,
    normalize_draft_urls,
)
from local_pulse.shared.image_validator import ImageValidationError
from local_pulse.shared.settings import settings
from local_pulse.shared.status_constants import DRAFT_SIGNED_URL_TTL_SECONDS, DRAFTS_PAGE_LIMIT

USER_EMAIL = "user@example.com"
USER_ID = "user-1"
IMAGE_PATH = f"{USER_ID}/draft.jpg"
SIGNED_URL = "https://signed.example/draft.jpg"
ERROR_MESSAGE = "boom"
URL_LIST = ["https://example.com/path"]


def _build_pool(conn: Any) -> MagicMock:
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    return pool


@pytest.mark.asyncio
async def test_list_drafts_scopes_to_user() -> None:
    conn = AsyncMock()
    conn.fetch.return_value = [
        {
            "id": "draft-1",
            "user_email": "user@example.com",
            "image_storage_path": None,
            "urls": json.dumps(URL_LIST),
            "ticket_url": None,
            "location_hint": None,
            "extra_context": None,
            "metadata": json.dumps({"poster_id": "poster-1"}),
            "created_at": "2025-01-01",
            "updated_at": "2025-01-01",
            "primary_media_storage_path": None,
            "primary_media_preview_path": None,
            "primary_media_type": None,
        }
    ]

    with patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)):
        result = await list_drafts(user={"email": USER_EMAIL, "id": USER_ID})

    assert isinstance(result, list)
    assert result[0]["user_email"] == USER_EMAIL
    assert result[0]["urls"] == URL_LIST
    assert result[0]["metadata"] == {"poster_id": "poster-1"}
    assert result[0]["primary_media_url"] is None
    args = conn.fetch.await_args.args
    assert USER_EMAIL in args
    assert DRAFTS_PAGE_LIMIT in args


@pytest.mark.asyncio
async def test_list_drafts_includes_primary_media_signed_url() -> None:
    """Regression: drafts list must expose a primary_media_url so the
    publish dashboard cards render the poster. Without this, drafts in
    production appear as empty white cards on the /publish page."""
    conn = AsyncMock()
    conn.fetch.return_value = [
        {
            "id": "draft-1",
            "user_email": USER_EMAIL,
            "image_storage_path": None,
            "urls": json.dumps([]),
            "ticket_url": None,
            "location_hint": None,
            "extra_context": None,
            "metadata": None,
            "event_data": None,
            "status": "ready",
            "error_message": None,
            "created_at": "2025-01-01",
            "updated_at": "2025-01-01",
            "primary_media_storage_path": f"{USER_ID}/poster.jpg",
            "primary_media_preview_path": None,
            "primary_media_type": "image",
        }
    ]
    signed_url = "https://signed.example/poster.jpg"

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.create_signed_url",
            new=AsyncMock(return_value=signed_url),
        ),
    ):
        result = await list_drafts(user={"email": USER_EMAIL, "id": USER_ID})

    assert result[0]["primary_media_url"] == signed_url
    # When no preview was generated, the thumb URL falls back to the full-res original.
    assert result[0]["primary_media_preview_url"] == signed_url


@pytest.mark.asyncio
async def test_list_drafts_does_not_expose_video_url_as_preview_image() -> None:
    """Regression: video drafts without a generated preview must NOT get
    their MP4 URL exposed as ``primary_media_preview_url``. The publish
    dashboard renders that field via ``<img>``, so falling back to the
    full-res video URL produced a broken thumbnail. Only image media may
    fall back to the original when no preview was generated.
    """
    conn = AsyncMock()
    conn.fetch.return_value = [
        {
            "id": "draft-video",
            "user_email": USER_EMAIL,
            "image_storage_path": None,
            "urls": json.dumps([]),
            "ticket_url": None,
            "location_hint": None,
            "extra_context": None,
            "metadata": None,
            "event_data": None,
            "status": "ready",
            "error_message": None,
            "created_at": "2025-01-01",
            "updated_at": "2025-01-01",
            "primary_media_storage_path": f"{USER_ID}/clip.mp4",
            "primary_media_preview_path": None,
            "primary_media_type": "video",
        }
    ]
    signed_url = "https://signed.example/clip.mp4"

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.create_signed_url",
            new=AsyncMock(return_value=signed_url),
        ),
    ):
        result = await list_drafts(user={"email": USER_EMAIL, "id": USER_ID})

    assert result[0]["primary_media_url"] == signed_url
    assert result[0]["primary_media_preview_url"] is None, (
        "Video draft should not fall back to the MP4 URL as a preview image."
    )


@pytest.mark.asyncio
async def test_list_drafts_splits_primary_media_url_from_preview() -> None:
    """Regression: ``primary_media_url`` must stay pinned to the full-res original
    even when a WebP preview exists. Consumers that render the full image (lightbox,
    click-through) would get a blurry 480px thumb if this field silently carried
    the preview URL.
    """
    conn = AsyncMock()
    conn.fetch.return_value = [
        {
            "id": "draft-1",
            "user_email": USER_EMAIL,
            "image_storage_path": None,
            "urls": json.dumps([]),
            "ticket_url": None,
            "location_hint": None,
            "extra_context": None,
            "metadata": None,
            "event_data": None,
            "status": "ready",
            "error_message": None,
            "created_at": "2025-01-01",
            "updated_at": "2025-01-01",
            "primary_media_storage_path": f"{USER_ID}/poster.jpg",
            "primary_media_preview_path": f"{USER_ID}/poster_preview.webp",
            "primary_media_type": "image",
        }
    ]

    async def _fake_signed(_bucket: str, path: str) -> str:
        if path.endswith("_preview.webp"):
            return "https://signed.example/preview.webp"
        return "https://signed.example/poster.jpg"

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.create_signed_url",
            new=AsyncMock(side_effect=_fake_signed),
        ),
    ):
        result = await list_drafts(user={"email": USER_EMAIL, "id": USER_ID})

    assert result[0]["primary_media_url"] == "https://signed.example/poster.jpg"
    assert result[0]["primary_media_preview_url"] == "https://signed.example/preview.webp"


@pytest.mark.asyncio
async def test_list_drafts_raises_when_db_unavailable() -> None:
    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", None),
        pytest.raises(HTTPException) as exc_info,
    ):
        await list_drafts(user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


@pytest.mark.asyncio
async def test_get_draft_returns_row() -> None:
    draft_id = uuid4()
    conn = AsyncMock()
    conn.fetchrow.return_value = {
        "id": str(draft_id),
        "user_email": USER_EMAIL,
        "image_storage_path": None,
        "urls": json.dumps(URL_LIST),
        "ticket_url": None,
        "location_hint": None,
        "extra_context": None,
        "metadata": json.dumps({"poster_id": "poster-1"}),
        "created_at": "2025-01-01",
        "updated_at": "2025-01-01",
        "primary_media_storage_path": None,
        "primary_media_preview_path": None,
        "primary_media_type": None,
    }

    with patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)):
        result = await get_draft(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert result["id"] == str(draft_id)
    assert result["user_email"] == USER_EMAIL
    assert result["urls"] == URL_LIST
    assert result["metadata"] == {"poster_id": "poster-1"}
    assert result["primary_media_url"] is None


@pytest.mark.asyncio
async def test_get_draft_returns_not_found() -> None:
    draft_id = uuid4()
    conn = AsyncMock()
    conn.fetchrow.return_value = None

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        pytest.raises(HTTPException) as exc_info,
    ):
        await get_draft(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.NOT_FOUND


def test_normalize_draft_urls_returns_strings() -> None:
    assert normalize_draft_urls(URL_LIST) == URL_LIST


def test_build_draft_update_fields_normalizes_payload() -> None:
    request = DraftRequest(urls=URL_LIST, ticket_url=URL_LIST[0])

    fields = build_draft_update_fields(request, USER_ID)

    assert fields["urls"] == URL_LIST
    assert fields["ticket_url"] == URL_LIST[0]


@pytest.mark.asyncio
async def test_create_draft_inserts_user_email() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = {
        "id": str(uuid4()),
        "user_email": USER_EMAIL,
        "image_storage_path": None,
        "urls": [],
        "ticket_url": None,
        "location_hint": None,
        "extra_context": None,
        "created_at": "2025-01-01",
        "updated_at": "2025-01-01",
    }

    with patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)):
        result = await create_draft(
            request=DraftRequest(urls=["https://example.com"]),
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["user_email"] == USER_EMAIL
    assert conn.fetchrow.await_args is not None


@pytest.mark.asyncio
async def test_delete_draft_removes_storage_object() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = {"image_storage_path": IMAGE_PATH, "metadata": None}
    conn.fetch.return_value = [
        {"storage_path": f"{USER_ID}/media.jpg", "preview_path": None}
    ]
    conn.transaction = MagicMock()
    conn.transaction.return_value.__aenter__.return_value = None
    conn.transaction.return_value.__aexit__.return_value = None
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch("local_pulse.public_runtime.api.draft_routes._storage.delete_object", new=AsyncMock()) as mock_delete,
    ):
        result = await delete_draft(
            draft_id=draft_id,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["status"] == "success"
    assert mock_delete.await_count == 1


@pytest.mark.asyncio
async def test_delete_draft_deletes_unpublished_poster() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetch.return_value = []
    conn.fetchrow.side_effect = [
        {"image_storage_path": IMAGE_PATH, "metadata": json.dumps({"poster_id": "poster-1"})},
        {"published": False},
    ]
    conn.execute = AsyncMock()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch("local_pulse.public_runtime.api.draft_routes._storage.delete_object", new=AsyncMock()),
    ):
        result = await delete_draft(
            draft_id=draft_id,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["status"] == "success"
    conn.execute.assert_awaited_with(
        "DELETE FROM posters WHERE poster_id = $1 AND uploaded_by = $2",
        "poster-1",
        USER_EMAIL,
    )


@pytest.mark.asyncio
async def test_delete_draft_keeps_published_poster() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetch.return_value = []
    conn.fetchrow.side_effect = [
        {"image_storage_path": IMAGE_PATH, "metadata": json.dumps({"poster_id": "poster-1"})},
        {"published": True},
    ]
    conn.execute = AsyncMock()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch("local_pulse.public_runtime.api.draft_routes._storage.delete_object", new=AsyncMock()),
    ):
        result = await delete_draft(
            draft_id=draft_id,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["status"] == "success"
    conn.execute.assert_not_called()


@pytest.mark.asyncio
async def test_delete_draft_skips_unowned_poster() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetch.return_value = []
    conn.fetchrow.side_effect = [
        {"image_storage_path": IMAGE_PATH, "metadata": json.dumps({"poster_id": "poster-1"})},
        None,
    ]
    conn.execute = AsyncMock()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch("local_pulse.public_runtime.api.draft_routes._storage.delete_object", new=AsyncMock()),
    ):
        result = await delete_draft(
            draft_id=draft_id,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["status"] == "success"
    conn.execute.assert_not_called()


@pytest.mark.asyncio
async def test_upload_draft_image_uploads_and_returns_path() -> None:
    file = UploadFile(filename="../evil.png", file=io.BytesIO(b"fake"))

    with (
        patch(
            "local_pulse.public_runtime.api.draft_routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch("local_pulse.public_runtime.api.draft_routes._storage.upload_object", new=AsyncMock()) as mock_upload,
    ):
        result = await upload_draft_image(
            file=file,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    image_path = result["image_storage_path"]
    assert image_path.startswith(f"{USER_ID}/")
    assert image_path.endswith(".png")
    mock_upload.assert_awaited()


@pytest.mark.asyncio
async def test_list_draft_media_returns_signed_urls() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetch.return_value = [
        {
            "id": str(uuid4()),
            "draft_id": str(draft_id),
            "media_type": "image",
            "storage_path": IMAGE_PATH,
            "preview_path": None,
            "sort_order": 0,
            "is_primary": True,
        }
    ]

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.create_signed_url",
            new=AsyncMock(return_value=SIGNED_URL),
        ),
    ):
        result = await list_draft_media(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert result[0]["media_url"] == SIGNED_URL
    assert result[0]["preview_url"] == SIGNED_URL


@pytest.mark.asyncio
async def test_list_draft_media_returns_not_found_when_missing() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetch.return_value = []
    conn.fetchval.return_value = None

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        pytest.raises(HTTPException) as exc_info,
    ):
        await list_draft_media(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.NOT_FOUND
    conn.fetchval.assert_awaited_once()


@pytest.mark.asyncio
async def test_upload_draft_media_persists_preview_path_when_preview_built() -> None:
    """Regression: uploading an image draft media should generate and persist
    a small WebP preview so the /publish dashboard serves thumbnails instead
    of the full-size signed URL."""
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetchrow.side_effect = [
        {"id": str(draft_id)},
        {"total": 0, "videos": 0},
        {"total": 0, "videos": 0},
        {
            "id": str(uuid4()),
            "draft_id": str(draft_id),
            "media_type": "image",
            "storage_path": IMAGE_PATH,
            "preview_path": f"{USER_ID}/abc_preview.webp",
            "sort_order": 0,
            "is_primary": True,
        },
    ]
    conn.fetchval.return_value = 1
    conn.transaction = MagicMock()
    conn.transaction.return_value.__aenter__.return_value = None
    conn.transaction.return_value.__aexit__.return_value = None

    file = UploadFile(filename="poster.png", file=io.BytesIO(b"fake"))
    upload_mock = AsyncMock()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch(
            "local_pulse.public_runtime.api.draft_routes.build_draft_image_preview",
            return_value=type("P", (), {"content": b"webp", "content_type": "image/webp", "suffix": ".webp"})(),
        ),
        patch("local_pulse.public_runtime.api.draft_routes._storage.upload_object", new=upload_mock),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.create_signed_url",
            new=AsyncMock(return_value=SIGNED_URL),
        ),
    ):
        result = await upload_draft_media(
            draft_id=draft_id,
            file=file,
            media_type="image",
            sort_order=0,
            is_primary=True,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert upload_mock.await_count == 2
    preview_upload = upload_mock.await_args_list[1]
    assert preview_upload.args[1].endswith("_preview.webp")
    assert preview_upload.args[2] == b"webp"
    assert preview_upload.args[3] == "image/webp"

    insert_call = conn.fetchrow.await_args_list[-1]
    assert insert_call.args[4] == preview_upload.args[1]
    assert result["preview_url"] == SIGNED_URL


@pytest.mark.asyncio
async def test_upload_draft_media_uploads_and_returns_payload() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetchrow.side_effect = [
        {"id": str(draft_id)},
        {"total": 0, "videos": 0},
        {"total": 0, "videos": 0},
        {
            "id": str(uuid4()),
            "draft_id": str(draft_id),
            "media_type": "image",
            "storage_path": IMAGE_PATH,
            "preview_path": None,
            "sort_order": 0,
            "is_primary": True,
        },
    ]
    conn.fetchval.return_value = 1
    conn.transaction = MagicMock()
    conn.transaction.return_value.__aenter__.return_value = None
    conn.transaction.return_value.__aexit__.return_value = None

    file = UploadFile(filename="poster.png", file=io.BytesIO(b"fake"))

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch("local_pulse.public_runtime.api.draft_routes._storage.upload_object", new=AsyncMock()),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.create_signed_url",
            new=AsyncMock(return_value=SIGNED_URL),
        ),
    ):
        result = await upload_draft_media(
            draft_id=draft_id,
            file=file,
            media_type="image",
            sort_order=0,
            is_primary=True,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["media_type"] == "image"
    assert result["media_url"] == SIGNED_URL


@pytest.mark.asyncio
async def test_sync_draft_media_updates_order() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    media_id = uuid4()
    conn.fetch.return_value = [{"id": media_id}]
    conn.transaction = MagicMock()
    conn.transaction.return_value.__aenter__.return_value = None
    conn.transaction.return_value.__aexit__.return_value = None

    request = DraftMediaSyncRequest(media=[{"id": media_id, "sort_order": 1, "is_primary": True}])

    with patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)):
        result = await sync_draft_media(
            draft_id=draft_id,
            request=request,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["status"] == "success"


@pytest.mark.asyncio
async def test_sync_draft_media_rejects_multiple_primary() -> None:
    draft_id = uuid4()
    media_id = uuid4()
    media_id_two = uuid4()
    request = DraftMediaSyncRequest(
        media=[
            {"id": media_id, "sort_order": 1, "is_primary": True},
            {"id": media_id_two, "sort_order": 2, "is_primary": True},
        ]
    )

    with pytest.raises(HTTPException) as exc_info:
        await sync_draft_media(
            draft_id=draft_id,
            request=request,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert exc_info.value.status_code == HTTPStatus.BAD_REQUEST


@pytest.mark.asyncio
async def test_sync_draft_media_empty_request_requires_owner() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    conn.fetchval.return_value = None
    request = DraftMediaSyncRequest(media=[])

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        pytest.raises(HTTPException) as exc_info,
    ):
        await sync_draft_media(
            draft_id=draft_id,
            request=request,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert exc_info.value.status_code == HTTPStatus.NOT_FOUND
    conn.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_draft_media_removes_storage_object() -> None:
    conn = AsyncMock()
    draft_id = uuid4()
    media_id = uuid4()
    conn.fetchrow.return_value = {"storage_path": IMAGE_PATH, "preview_path": None}

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch("local_pulse.public_runtime.api.draft_routes._storage.delete_object", new=AsyncMock()) as mock_delete,
    ):
        result = await delete_draft_media(
            draft_id=draft_id,
            media_id=media_id,
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["status"] == "success"
    mock_delete.assert_awaited_once_with(settings.drafts_bucket_name, IMAGE_PATH)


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

    with patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)):
        result = await update_draft(
            draft_id=draft_id,
            request=DraftRequest(location_hint="Paris"),
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert result["location_hint"] == "Paris"
    assert conn.fetchrow.await_args is not None


def test_draft_request_strips_optional_strings() -> None:
    request = DraftRequest(
        image_storage_path="  ",
        ticket_url=None,
        location_hint=" ",
        extra_context="",
    )

    assert request.image_storage_path is None
    assert request.location_hint is None
    assert request.extra_context is None


@pytest.mark.asyncio
async def test_create_draft_requires_email() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await create_draft(request=DraftRequest(), user={"id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.asyncio
async def test_create_draft_requires_user_id() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await create_draft(request=DraftRequest(), user={"email": USER_EMAIL})

    assert exc_info.value.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.asyncio
async def test_create_draft_raises_when_db_unavailable() -> None:
    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", None),
        pytest.raises(HTTPException) as exc_info,
    ):
        await create_draft(request=DraftRequest(), user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


@pytest.mark.asyncio
async def test_create_draft_raises_when_row_missing() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = None

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        pytest.raises(HTTPException) as exc_info,
    ):
        await create_draft(request=DraftRequest(), user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


@pytest.mark.asyncio
async def test_update_draft_requires_fields() -> None:
    draft_id = uuid4()

    with pytest.raises(HTTPException) as exc_info:
        await update_draft(
            draft_id=draft_id,
            request=DraftRequest(),
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert exc_info.value.status_code == HTTPStatus.BAD_REQUEST




@pytest.mark.asyncio
async def test_update_draft_returns_not_found() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = None
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        pytest.raises(HTTPException) as exc_info,
    ):
        await update_draft(
            draft_id=draft_id,
            request=DraftRequest(location_hint="Paris"),
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert exc_info.value.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.asyncio
async def test_update_draft_rejects_empty_payload() -> None:
    draft_id = uuid4()

    with pytest.raises(HTTPException) as exc_info:
        await update_draft(
            draft_id=draft_id,
            request=DraftRequest(),
            user={"email": USER_EMAIL, "id": USER_ID},
        )

    assert exc_info.value.status_code == HTTPStatus.BAD_REQUEST


@pytest.mark.asyncio
async def test_delete_draft_returns_not_found() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = None
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        pytest.raises(HTTPException) as exc_info,
    ):
        await delete_draft(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.asyncio
async def test_delete_draft_skips_storage_delete_when_no_path() -> None:
    conn = AsyncMock()
    conn.fetch.return_value = []
    conn.fetchrow.return_value = {"metadata": None}
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.delete_object",
            new=AsyncMock(),
        ) as mock_delete,
    ):
        payload = await delete_draft(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert payload["status"] == "success"
    mock_delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_draft_handles_storage_delete_error() -> None:
    conn = AsyncMock()
    conn.fetch.return_value = [
        {"storage_path": f"{USER_ID}/media.jpg", "preview_path": None}
    ]
    conn.fetchrow.return_value = {"metadata": None}
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.delete_object",
            new=AsyncMock(side_effect=RuntimeError(ERROR_MESSAGE)),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await delete_draft(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


@pytest.mark.asyncio
async def test_upload_draft_image_handles_validation_error() -> None:
    file = UploadFile(filename="draft.jpg", file=io.BytesIO(b"fake"))

    with (
        patch(
            "local_pulse.public_runtime.api.draft_routes.validate_image_upload",
            new=AsyncMock(side_effect=ImageValidationError(ERROR_MESSAGE)),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await upload_draft_image(file=file, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.BAD_REQUEST


@pytest.mark.asyncio
async def test_upload_draft_image_handles_upload_error() -> None:
    file = UploadFile(filename="draft.jpg", file=io.BytesIO(b"fake"))

    with (
        patch(
            "local_pulse.public_runtime.api.draft_routes.validate_image_upload",
            new=AsyncMock(return_value=(".png", b"data")),
        ),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.upload_object",
            new=AsyncMock(side_effect=RuntimeError(ERROR_MESSAGE)),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await upload_draft_image(file=file, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


@pytest.mark.asyncio
async def test_get_draft_image_url_requires_database() -> None:
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", None),
        pytest.raises(HTTPException) as exc_info,
    ):
        await get_draft_image_url(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR


@pytest.mark.asyncio
async def test_get_draft_image_url_not_found() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = None
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        pytest.raises(HTTPException) as exc_info,
    ):
        await get_draft_image_url(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.asyncio
async def test_get_draft_image_url_returns_signed_url() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = {"image_storage_path": IMAGE_PATH}
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.create_signed_url",
            new=AsyncMock(return_value=SIGNED_URL),
        ),
    ):
        payload = await get_draft_image_url(
            draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID}
        )

    assert payload["signed_url"] == SIGNED_URL
    assert payload["expires_in"] == DRAFT_SIGNED_URL_TTL_SECONDS


@pytest.mark.asyncio
async def test_get_draft_image_url_handles_signing_error() -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = {"image_storage_path": IMAGE_PATH}
    draft_id = uuid4()

    with (
        patch("local_pulse.public_runtime.api.draft_routes.db.pool", _build_pool(conn)),
        patch(
            "local_pulse.public_runtime.api.draft_routes._storage.create_signed_url",
            new=AsyncMock(side_effect=RuntimeError(ERROR_MESSAGE)),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await get_draft_image_url(draft_id=draft_id, user={"email": USER_EMAIL, "id": USER_ID})

    assert exc_info.value.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
