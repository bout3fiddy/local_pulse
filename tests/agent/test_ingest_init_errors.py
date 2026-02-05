from __future__ import annotations

import io
import shutil
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException, UploadFile
from starlette import status
from starlette.datastructures import Headers

from apps.agent.api import routes
from apps.agent.api.rate_limiter import RateLimiter
from apps.agent.api.run_registry import RunRegistry
from apps.agent.util.run_artifacts import run_root


@pytest.mark.asyncio
async def test_ingest_marks_run_failed_when_draft_creation_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = RunRegistry()
    limiter = RateLimiter(limit=1000, window_seconds=60)

    async def fail_create_draft(*_: object, **__: object) -> str:
        raise RuntimeError("boom")

    monkeypatch.setattr(routes, "_create_draft", fail_create_draft)

    file = UploadFile(
        io.BytesIO(b"hello"),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with pytest.raises(HTTPException) as exc_info:
        await routes.ingest(
            file=file,
            registry=registry,
            limiter=limiter,
            db_pool=MagicMock(),
            _user_email="user@example.com",
            mode="agentic",
            draft_id=None,
            user_provided_urls=None,
            metadata=None,
            search_overrides=None,
            location_hint=None,
            venue_place_id=None,
            extra_context=None,
            ticketing_url=None,
            authorization=None,
        )

    assert exc_info.value.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR

    records = list(registry._runs.values())
    assert len(records) == 1
    record = records[0]
    assert record.status == "failed"
    assert record.idempotency_key

    # Retry with the same idempotency key should not return the stuck run.
    record_retry, created_retry = await registry.create_or_get_run(
        mode="agentic",
        draft_id="draft-retry",
        owner_email="user@example.com",
        idempotency_key=record.idempotency_key,
    )
    assert created_retry is True
    assert record_retry.run_id != record.run_id

    for run_dir in (record.run_dir, record_retry.run_dir):
        if run_dir:
            shutil.rmtree(run_dir, ignore_errors=True)
    root = run_root()
    if root.exists() and not any(root.iterdir()):
        root.rmdir()


def test_infer_media_type_prefers_video_extension() -> None:
    file = UploadFile(
        io.BytesIO(b"video-bytes"),
        filename="poster.mp4",
        headers=Headers({"content-type": "image/jpeg"}),
    )

    assert routes._infer_media_type(file) == "video"


@pytest.mark.asyncio
async def test_prepare_invalid_mode_marks_run_failed() -> None:
    registry = RunRegistry()
    limiter = RateLimiter(limit=1000, window_seconds=60)
    file = UploadFile(
        io.BytesIO(b"hello"),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with pytest.raises(HTTPException) as exc_info:
        await routes.prepare(
            file=file,
            registry=registry,
            limiter=limiter,
            db_pool=MagicMock(),
            _user_email="user@example.com",
            mode="manual",
            user_provided_urls=None,
            metadata=None,
            pre_input=None,
            search_overrides=None,
            budgets=None,
            scraper_mode=None,
            enrichment_providers=None,
            force_prepare=False,
            location_hint=None,
            venue_place_id=None,
            extra_context=None,
            ticketing_url=None,
        )

    assert exc_info.value.status_code == status.HTTP_400_BAD_REQUEST
    records = list(registry._runs.values())
    assert len(records) == 1
    record = records[0]
    assert record.status == "failed"

    if record.run_dir:
        shutil.rmtree(record.run_dir, ignore_errors=True)
    root = run_root()
    if root.exists() and not any(root.iterdir()):
        root.rmdir()


@pytest.mark.asyncio
async def test_ingest_idempotency_hit_updates_returned_draft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = RunRegistry()
    limiter = RateLimiter(limit=1000, window_seconds=60)

    file_bytes = b"same"
    idempotency_key = routes._compute_idempotency_key(metadata=None, file_bytes=file_bytes)
    record, created = await registry.create_or_get_run(
        mode="agentic",
        draft_id="draft-existing",
        owner_email="user@example.com",
        idempotency_key=idempotency_key,
    )
    assert created is True

    calls: dict[str, str] = {}

    async def fake_update_draft(
        *, draft_id: str, metadata: dict[str, object], authorization: str | None
    ) -> None:
        _ = metadata, authorization
        calls["draft_id"] = draft_id

    monkeypatch.setattr(routes, "_update_draft", fake_update_draft)

    file = UploadFile(
        io.BytesIO(file_bytes),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )
    response = await routes.ingest(
        file=file,
        registry=registry,
        limiter=limiter,
        db_pool=MagicMock(),
        _user_email="user@example.com",
        mode="agentic",
        draft_id="draft-request",
        user_provided_urls=None,
        metadata=None,
        search_overrides=None,
        location_hint=None,
        venue_place_id=None,
        extra_context=None,
        ticketing_url=None,
        authorization=None,
    )
    assert response.idempotency_hit is True
    assert response.run_id == record.run_id
    assert response.draft_id == "draft-existing"
    assert calls["draft_id"] == "draft-existing"

    if record.run_dir:
        shutil.rmtree(record.run_dir, ignore_errors=True)
    root = run_root()
    if root.exists() and not any(root.iterdir()):
        root.rmdir()
