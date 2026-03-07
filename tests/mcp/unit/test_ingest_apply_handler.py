"""Unit tests for MCP ingest apply handler."""

import json
import os
from datetime import datetime, timezone
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from local_pulse.mcp.security.tokens import MCPPrincipal
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import (
    CapabilitiesGetArgs,
    IngestApplyDraftArgs,
    IngestGetDirectivesArgs,
    IngestGetRunStatusArgs,
    IngestValidateApplyRequestArgs,
    IngestValidateVisionResultArgs,
)
from local_pulse.shared.entity_limits import MAX_VENUE_NAME_LENGTH

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.mcp.repositories import (  # noqa: E402
    draft_repository,
)
from local_pulse.mcp.services import (  # noqa: E402
    _handler_helpers,
    ingest_apply_service,
    tool_handlers,
    tool_handlers_capabilities,
    tool_handlers_ingest,
)

OWNER_EMAIL = "owner@example.com"
DRAFT_ID = "00000000-0000-0000-0000-000000000321"
RUN_ID = UUID("00000000-0000-0000-0000-000000000654")


def _build_context() -> ToolContext:
    principal = MCPPrincipal(
        user_id="00000000-0000-0000-0000-000000000111",
        user_email=OWNER_EMAIL,
        token_id="00000000-0000-0000-0000-000000000222",
        scope="write",
    )
    return ToolContext(authorization="Bearer lp_mcp_test", principal=principal)


def _base_run_row() -> dict[str, object]:
    now = datetime.now(timezone.utc)
    return {
        "id": RUN_ID,
        "draft_id": UUID(DRAFT_ID),
        "owner_email": OWNER_EMAIL,
        "status": "queued",
        "poster_id": None,
        "event_url": None,
        "error_message": None,
        "blockers": [],
        "idempotency_key": None,
        "created_at": now,
        "updated_at": now,
    }


def _draft_row(*, location_hint: str = "Utrecht, Netherlands") -> dict[str, object]:
    now = datetime.now(timezone.utc)
    return {
        "id": UUID(DRAFT_ID),
        "user_email": OWNER_EMAIL,
        "image_storage_path": None,
        "urls": [],
        "ticket_url": None,
        "location_hint": location_hint,
        "extra_context": None,
        "status": "uploading",
        "error_message": None,
        "metadata": {},
        "created_at": now,
        "updated_at": now,
    }


class _FakeAcquire:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def __aenter__(self) -> object:
        return self._conn

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _FakePool:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    def acquire(self) -> _FakeAcquire:
        return _FakeAcquire(self._conn)


class _OwnershipConn:
    def __init__(self, poster_row: dict[str, object] | None) -> None:
        self.poster_row = poster_row
        self.calls: list[tuple[str, tuple[object, ...]]] = []

    async def fetchrow(self, query: str, *args: object) -> dict[str, object] | None:
        self.calls.append((" ".join(query.split()), args))
        return self.poster_row


class _FakeTransaction:
    def __init__(self, conn: "_ConnWithTransaction") -> None:
        self._conn = conn

    async def __aenter__(self) -> "_FakeTransaction":
        self._conn.transaction_entries += 1
        return self

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        self._conn.transaction_exits += 1
        return False


class _ConnWithTransaction:
    def __init__(self) -> None:
        self.transaction_entries = 0
        self.transaction_exits = 0

    def transaction(self) -> _FakeTransaction:
        return _FakeTransaction(self)


class _DraftUpdateConn:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...]]] = []

    async def fetchrow(self, query: str, *args: object) -> dict[str, object] | None:
        self.calls.append((" ".join(query.split()), args))
        return {"id": UUID(DRAFT_ID)}


class _IngestRunConn:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row
        self.calls: list[tuple[str, tuple[object, ...]]] = []

    async def fetchrow(self, query: str, *args: object) -> dict[str, object] | None:
        self.calls.append((" ".join(query.split()), args))
        return self.row


def _research_payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "sources": [
            {
                "url": "https://example.com/event",
                "source_type": "event",
                "confidence": 0.97,
                "evidence_snippets": ["Official event page with date/time/venue"],
            },
            {
                "url": "https://example.com/tickets",
                "source_type": "ticketing",
                "confidence": 0.91,
                "evidence_snippets": ["Ticketing page with matching title and schedule"],
            },
        ],
        "selection": {
            "event_page_url": "https://example.com/event",
            "ticketing_url": "https://example.com/tickets",
            "location_hint": "Utrecht, Netherlands",
            "venue_place_id": None,
            "extra_context": "Confirmed free-entry community art event.",
        },
        "ingestion_metadata": {
            "user_provided_urls": [
                "https://example.com/event",
                "https://example.com/tickets",
            ],
            "ticketing_url": "https://example.com/tickets",
            "location_hint": "Utrecht, Netherlands",
            "venue_place_id": None,
            "extra_context": "Caller-side evidence package.",
            "metadata": {"source": "unit-test"},
        },
    }


def _stage0_payload(
    *,
    retrieval_method: str = "direct_image_url",
    include_events: bool = True,
    event_datetime: str = "2026-01-15T20:00:00+01:00",
) -> dict[str, object]:
    events: list[dict[str, object]] = []
    if include_events:
        events = [
            {
                "title": "Jazz Night at TivoliVredenburg",
                "datetime": event_datetime,
                "location": "Utrecht",
            }
        ]

    return {
        "research_payload": _research_payload(),
        "vision_result": {
            "poster_text": "Jazz Night",
            "events": events,
        },
        "vision_media_provenance": [
            {
                "source_url": "https://example.com/poster.jpg",
                "source_domain": "example.com",
                "retrieval_method": retrieval_method,
                "is_primary": True,
            }
        ],
        "vision_model": "gpt-4.1-mini",
        "vision_processing_time": 0.25,
    }


def _prompt_receipts() -> list[dict[str, str]]:
    hashes = tool_handlers._expected_prompt_hashes()  # noqa: SLF001 - internal contract fixture
    return [
        {
            "prompt_key": key,
            "prompt_hash": prompt_hash,
            "model": "gpt-5",
        }
        for key, prompt_hash in hashes.items()
    ]


def _make_run_update_stub(run_row: dict[str, object]) -> AsyncMock:
    async def fake_update_ingest_run(**kwargs: object) -> dict[str, object]:
        updated = dict(run_row)
        status = kwargs.get("status")
        if isinstance(status, str):
            updated["status"] = status
        poster_id = kwargs.get("poster_id")
        if isinstance(poster_id, str):
            updated["poster_id"] = UUID(poster_id)
        event_url = kwargs.get("event_url")
        if isinstance(event_url, str):
            updated["event_url"] = event_url
        updated["error_message"] = kwargs.get("error_message")
        blockers = kwargs.get("blockers")
        updated["blockers"] = blockers if isinstance(blockers, list) else []
        return updated

    return AsyncMock(side_effect=fake_update_ingest_run)


def _media_specs(*, primary: bool = True) -> list[tool_handlers.DraftMediaSpec]:
    return [
        tool_handlers.DraftMediaSpec(
            media_type="image",
            storage_path="r2://drafts/owner/poster-a.jpg",
            sort_order=0,
            is_primary=primary,
        ),
        tool_handlers.DraftMediaSpec(
            media_type="video",
            storage_path="r2://drafts/owner/poster-b.mp4",
            sort_order=2,
            is_primary=False,
        ),
    ]


def test_build_prepare_media_specs_returns_typed_specs_and_primary_fallback() -> None:
    specs = tool_handlers._build_prepare_media_specs(  # noqa: SLF001
        media_rows=[
            {
                "media_type": "image",
                "storage_path": "r2://drafts/owner/poster-a.jpg",
                "sort_order": "3",
                "is_primary": False,
            },
            {
                "media_type": "image",
                "storage_path": "r2://drafts/owner/poster-b.jpg",
                "sort_order": 1,
                "is_primary": False,
            },
        ],
        draft_row=_draft_row(),
    )

    assert len(specs) == 2
    assert isinstance(specs[0], tool_handlers.DraftMediaSpec)
    assert specs[0].is_primary is True
    assert specs[0].sort_order == 3
    assert specs[1].is_primary is False


@pytest.mark.asyncio
async def test_build_ingestion_upload_inputs_accepts_typed_media_specs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    download_media = AsyncMock(side_effect=[b"poster-a", b"poster-b"])
    monkeypatch.setattr(ingest_apply_service, "_download_draft_media_bytes", download_media)

    inputs = await tool_handlers._build_ingestion_upload_inputs(  # noqa: SLF001
        media_specs=_media_specs(),
    )

    assert inputs.primary_file is not None
    assert inputs.primary_media_type == "image"
    assert inputs.primary_sort_order == 0
    assert len(inputs.additional_files) == 1
    assert inputs.media_types_json == json.dumps(["video"])
    assert inputs.media_order_json == json.dumps([2])
    assert download_media.await_count == 2


@pytest.mark.asyncio
async def test_ingest_run_store_fetch_by_idempotency_queries_latest_row() -> None:
    conn = _IngestRunConn(_base_run_row())
    store = tool_handlers.IngestRunStore(pool=_FakePool(conn))

    result = await store.fetch_by_idempotency(
        draft_id=UUID(DRAFT_ID),
        owner_email=OWNER_EMAIL,
        idempotency_key="idem-123",
    )

    assert result is not None
    assert result["id"] == RUN_ID
    assert len(conn.calls) == 1
    query, args = conn.calls[0]
    assert "ORDER BY created_at DESC" in query
    assert args == (UUID(DRAFT_ID), OWNER_EMAIL, "idem-123")


@pytest.mark.asyncio
async def test_ingest_run_store_update_serializes_blockers_json() -> None:
    conn = _IngestRunConn(_base_run_row())
    store = tool_handlers.IngestRunStore(pool=_FakePool(conn))

    result = await store.update(
        run_id=RUN_ID,
        owner_email=OWNER_EMAIL,
        updates={
            "status": "failed",
            "blockers": ["missing_primary_media"],
        },
        conn=conn,
    )

    assert result is not None
    assert len(conn.calls) == 1
    query, args = conn.calls[0]
    assert "blockers = $2::jsonb" in query
    assert json.loads(str(args[1])) == ["missing_primary_media"]


@pytest.mark.asyncio
async def test_ingest_apply_returns_blocker_when_stage0_events_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    conn = _ConnWithTransaction()
    update_ingest_run = _make_run_update_stub(run_row)
    save_draft_state = AsyncMock(return_value=None)

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row)
    )
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", update_ingest_run)
    monkeypatch.setattr(draft_repository, "save_draft_processing_state", save_draft_state)
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(include_events=False),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert result["publish_ready"] is False
    assert "missing_vision_events" in result["blockers"]
    assert conn.transaction_entries == 1
    assert conn.transaction_exits == 1

    update_kwargs = update_ingest_run.await_args.kwargs
    assert update_kwargs["conn"] is conn
    assert update_kwargs["status"] == tool_handlers.RUN_STATUS_FAILED

    save_kwargs = save_draft_state.await_args.kwargs
    assert save_kwargs["conn"] is conn
    assert save_kwargs["status"] == "failed"
    assert save_kwargs["error_message"] == "Invalid stage0_payload"


@pytest.mark.asyncio
async def test_ingest_apply_treats_prompt_receipt_mismatch_as_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    conn = _ConnWithTransaction()

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row)
    )
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", _make_run_update_stub(run_row))
    monkeypatch.setattr(
        tool_handlers_ingest,
        "fetch_draft_media_rows",
        AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(
        draft_repository, "save_draft_processing_state", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=[{"prompt_key": "system", "prompt_hash": "ffffffff"}],
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert result["publish_ready"] is False
    assert "missing_primary_media" in result["blockers"]
    assert "directives_profile_mismatch" not in result["blockers"]
    assert "directives_profile_mismatch" in result["quality_warnings"]


@pytest.mark.asyncio
async def test_ingest_apply_rejects_webpage_screenshot_vision_provenance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    conn = _ConnWithTransaction()
    update_ingest_run = _make_run_update_stub(run_row)
    save_draft_state = AsyncMock(return_value=None)

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row)
    )
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", update_ingest_run)
    monkeypatch.setattr(draft_repository, "save_draft_processing_state", save_draft_state)
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(retrieval_method="webpage_screenshot"),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert result["publish_ready"] is False
    assert "screenshot_media_disallowed" in result["blockers"]
    assert conn.transaction_entries == 1
    assert conn.transaction_exits == 1

    update_kwargs = update_ingest_run.await_args.kwargs
    assert update_kwargs["conn"] is conn
    assert update_kwargs["status"] == tool_handlers.RUN_STATUS_FAILED

    save_kwargs = save_draft_state.await_args.kwargs
    assert save_kwargs["conn"] is conn
    assert save_kwargs["status"] == "failed"
    assert save_kwargs["error_message"] == "Invalid stage0_payload"


@pytest.mark.asyncio
async def test_ingest_apply_hands_off_to_ingestion_upload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    captured_upload: dict[str, object] = {}
    conn = _ConnWithTransaction()

    async def fake_invoke_ingestion_upload(**kwargs: object) -> dict[str, object]:
        captured_upload.update(kwargs)
        return {
            "success": True,
            "accepted": True,
            "poster_id": "11111111-1111-1111-1111-111111111111",
            "event_url": "https://localpulse.test/event/11111111-1111-1111-1111-111111111111/",
            "is_duplicate": False,
            "message": "Poster uploaded successfully",
        }

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    fetch_draft_mock = AsyncMock(side_effect=[draft_row, draft_row])
    monkeypatch.setattr(tool_handlers_ingest, "_fetch_draft_for_owner", fetch_draft_mock)
    monkeypatch.setattr(ingest_apply_service, "_fetch_draft_for_owner", fetch_draft_mock)
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", _make_run_update_stub(run_row))
    monkeypatch.setattr(
        draft_repository, "save_draft_processing_state", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )
    monkeypatch.setattr(
        ingest_apply_service,
        "_download_draft_media_bytes",
        AsyncMock(return_value=b"poster-bytes"),
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "invoke_ingestion_upload",
        AsyncMock(side_effect=fake_invoke_ingestion_upload),
    )
    sync_mock = AsyncMock(side_effect=lambda **kwargs: kwargs["run_row"])
    monkeypatch.setattr(tool_handlers_ingest, "sync_processing_run_from_poster_state", sync_mock)
    monkeypatch.setattr(ingest_apply_service, "sync_processing_run_from_poster_state", sync_mock)
    pub_mock = AsyncMock(return_value={"publish_ready": True})
    monkeypatch.setattr(tool_handlers_ingest, "compute_draft_publishability", pub_mock)
    monkeypatch.setattr(ingest_apply_service, "compute_draft_publishability", pub_mock)
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "processing"
    assert result["publish_ready"] is True
    assert result["poster_id"] == "11111111-1111-1111-1111-111111111111"
    assert captured_upload["draft_id"] == DRAFT_ID
    assert captured_upload["user_provided_urls"] == [
        "https://example.com/event",
        "https://example.com/tickets",
    ]
    assert captured_upload["event_title"] == "Jazz Night at TivoliVredenburg"
    assert captured_upload["event_datetime"] == "2026-01-15T20:00:00+01:00"
    assert captured_upload["venue_name"] == "Utrecht"


@pytest.mark.asyncio
async def test_ingest_apply_drops_non_iso_stage0_datetime_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    captured_upload: dict[str, object] = {}
    conn = _ConnWithTransaction()

    async def fake_invoke_ingestion_upload(**kwargs: object) -> dict[str, object]:
        captured_upload.update(kwargs)
        return {
            "success": True,
            "accepted": True,
            "poster_id": "11111111-1111-1111-1111-111111111111",
            "event_url": "https://localpulse.test/event/11111111-1111-1111-1111-111111111111/",
            "is_duplicate": False,
            "message": "Poster uploaded successfully",
        }

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    fetch_draft_mock = AsyncMock(side_effect=[draft_row, draft_row])
    monkeypatch.setattr(tool_handlers_ingest, "_fetch_draft_for_owner", fetch_draft_mock)
    monkeypatch.setattr(ingest_apply_service, "_fetch_draft_for_owner", fetch_draft_mock)
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", _make_run_update_stub(run_row))
    monkeypatch.setattr(
        draft_repository, "save_draft_processing_state", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )
    monkeypatch.setattr(
        ingest_apply_service,
        "_download_draft_media_bytes",
        AsyncMock(return_value=b"poster-bytes"),
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "invoke_ingestion_upload",
        AsyncMock(side_effect=fake_invoke_ingestion_upload),
    )
    sync_mock = AsyncMock(side_effect=lambda **kwargs: kwargs["run_row"])
    monkeypatch.setattr(tool_handlers_ingest, "sync_processing_run_from_poster_state", sync_mock)
    monkeypatch.setattr(ingest_apply_service, "sync_processing_run_from_poster_state", sync_mock)
    pub_mock = AsyncMock(return_value={"publish_ready": True})
    monkeypatch.setattr(tool_handlers_ingest, "compute_draft_publishability", pub_mock)
    monkeypatch.setattr(ingest_apply_service, "compute_draft_publishability", pub_mock)
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(event_datetime="next friday at 8pm"),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "processing"
    assert captured_upload["event_datetime"] is None


@pytest.mark.asyncio
async def test_ingest_apply_truncates_location_hint_fallback_for_venue_city(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    long_location_hint = "U" * (MAX_VENUE_NAME_LENGTH + 27)
    draft_row = _draft_row(location_hint=long_location_hint)
    captured_upload: dict[str, object] = {}
    conn = _ConnWithTransaction()

    async def fake_invoke_ingestion_upload(**kwargs: object) -> dict[str, object]:
        captured_upload.update(kwargs)
        return {
            "success": True,
            "accepted": True,
            "poster_id": "11111111-1111-1111-1111-111111111111",
            "event_url": "https://localpulse.test/event/11111111-1111-1111-1111-111111111111/",
            "is_duplicate": False,
            "message": "Poster uploaded successfully",
        }

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    fetch_draft_mock = AsyncMock(side_effect=[draft_row, draft_row])
    monkeypatch.setattr(tool_handlers_ingest, "_fetch_draft_for_owner", fetch_draft_mock)
    monkeypatch.setattr(ingest_apply_service, "_fetch_draft_for_owner", fetch_draft_mock)
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", _make_run_update_stub(run_row))
    monkeypatch.setattr(
        draft_repository, "save_draft_processing_state", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )
    monkeypatch.setattr(
        ingest_apply_service,
        "_download_draft_media_bytes",
        AsyncMock(return_value=b"poster-bytes"),
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "invoke_ingestion_upload",
        AsyncMock(side_effect=fake_invoke_ingestion_upload),
    )
    sync_mock = AsyncMock(side_effect=lambda **kwargs: kwargs["run_row"])
    monkeypatch.setattr(tool_handlers_ingest, "sync_processing_run_from_poster_state", sync_mock)
    monkeypatch.setattr(ingest_apply_service, "sync_processing_run_from_poster_state", sync_mock)
    pub_mock = AsyncMock(return_value={"publish_ready": True})
    monkeypatch.setattr(tool_handlers_ingest, "compute_draft_publishability", pub_mock)
    monkeypatch.setattr(ingest_apply_service, "compute_draft_publishability", pub_mock)
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    stage0_payload = _stage0_payload()
    stage0_payload["research_payload"]["selection"]["location_hint"] = long_location_hint
    stage0_payload["research_payload"]["ingestion_metadata"]["location_hint"] = long_location_hint

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=stage0_payload,
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "processing"
    assert captured_upload["venue_city"] == long_location_hint[:MAX_VENUE_NAME_LENGTH]
    assert len(str(captured_upload["venue_city"])) == MAX_VENUE_NAME_LENGTH


@pytest.mark.asyncio
async def test_ingest_apply_maps_upload_runtime_model_failure_to_system_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    conn = _ConnWithTransaction()

    async def fake_invoke_ingestion_upload(**_: object) -> dict[str, object]:
        raise RuntimeError(
            "OpenAI Codex error 400: model anthropic/claude-haiku-4.5 is not supported"
        )

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", _make_run_update_stub(run_row))
    monkeypatch.setattr(
        draft_repository, "save_draft_processing_state", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )
    monkeypatch.setattr(
        ingest_apply_service,
        "_download_draft_media_bytes",
        AsyncMock(return_value=b"poster-bytes"),
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "invoke_ingestion_upload",
        AsyncMock(side_effect=fake_invoke_ingestion_upload),
    )
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert result["blockers"] == []
    assert result["system_error_code"] == "runtime_model_config"


@pytest.mark.asyncio
async def test_ingest_apply_missing_directives_is_warning_not_blocker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    fetch_media_rows = AsyncMock(return_value=[])
    conn = _ConnWithTransaction()

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", _make_run_update_stub(run_row))
    monkeypatch.setattr(tool_handlers_ingest, "fetch_draft_media_rows", fetch_media_rows)
    monkeypatch.setattr(
        draft_repository, "save_draft_processing_state", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version=None,
        prompt_receipts=[],
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert "missing_primary_media" in result["blockers"]
    assert "directives_not_loaded" not in result["blockers"]
    assert "directives_not_loaded" in result["quality_warnings"]
    fetch_media_rows.assert_awaited_once()


@pytest.mark.asyncio
async def test_ingest_apply_idempotency_reuses_failed_run_without_insert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    run_row["status"] = "failed"
    run_row["blockers"] = ["apply_failed"]
    draft_row = _draft_row()
    create_run_mock = AsyncMock(return_value=_base_run_row())

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=run_row)
    )
    monkeypatch.setattr(
        tool_handlers_ingest, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row)
    )
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", create_run_mock)
    monkeypatch.setattr(
        tool_handlers_ingest,
        "compute_draft_publishability",
        AsyncMock(return_value={"publish_ready": False}),
    )
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", object())

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        idempotency_key="dedupe-key-1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["idempotency_hit"] is True
    assert result["status"] == "failed"
    create_run_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_ingest_get_run_status_syncs_processing_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    run_row["status"] = "processing"
    run_row["poster_id"] = UUID("11111111-1111-1111-1111-111111111111")
    synced_row = dict(run_row)
    synced_row["status"] = "compiled"
    draft_row = _draft_row()

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_for_owner", AsyncMock(return_value=run_row)
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "sync_processing_run_from_poster_state",
        AsyncMock(return_value=synced_row),
    )
    monkeypatch.setattr(
        tool_handlers_ingest, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row)
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "compute_draft_publishability",
        AsyncMock(return_value={"publish_ready": False}),
    )

    result = await tool_handlers_ingest.ingest_get_run_status_handler(
        IngestGetRunStatusArgs(run_id=str(RUN_ID)),
        _build_context(),
    )

    assert result["status"] == "compiled"


@pytest.mark.asyncio
async def test_ingest_apply_persists_run_and_draft_state_in_single_transaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    conn = _ConnWithTransaction()
    update_ingest_run = _make_run_update_stub(run_row)
    save_draft_state = AsyncMock(return_value=None)

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row)
    )
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", update_ingest_run)
    monkeypatch.setattr(draft_repository, "save_draft_processing_state", save_draft_state)
    monkeypatch.setattr(tool_handlers_ingest, "fetch_draft_media_rows", AsyncMock(return_value=[]))
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert "missing_primary_media" in result["blockers"]
    assert conn.transaction_entries == 1
    assert conn.transaction_exits == 1

    update_kwargs = update_ingest_run.await_args.kwargs
    assert update_kwargs["conn"] is conn
    assert update_kwargs["status"] == tool_handlers.RUN_STATUS_FAILED

    save_kwargs = save_draft_state.await_args.kwargs
    assert save_kwargs["conn"] is conn
    assert save_kwargs["status"] == "failed"
    assert save_kwargs["error_message"] == "Draft has no primary media"


@pytest.mark.asyncio
async def test_ingest_apply_primary_file_type_failure_syncs_draft_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_row = _base_run_row()
    draft_row = _draft_row()
    conn = _ConnWithTransaction()
    update_ingest_run = _make_run_update_stub(run_row)
    save_draft_state = AsyncMock(return_value=None)

    monkeypatch.setattr(
        tool_handlers_ingest, "fetch_ingest_run_by_idempotency", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(
        tool_handlers_ingest, "_fetch_draft_for_owner", AsyncMock(return_value=draft_row)
    )
    monkeypatch.setattr(tool_handlers_ingest, "create_ingest_run", AsyncMock(return_value=run_row))
    monkeypatch.setattr(draft_repository, "update_ingest_run", update_ingest_run)
    monkeypatch.setattr(draft_repository, "save_draft_processing_state", save_draft_state)
    monkeypatch.setattr(
        tool_handlers_ingest,
        "fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "storage_path": "https://example.com/poster.jpg",
                    "media_type": "image",
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "build_ingestion_upload_inputs",
        AsyncMock(
            return_value=tool_handlers.IngestionUploadInputs(
                primary_file=object(),
                additional_files=[],
                primary_media_type="image",
                primary_sort_order=0,
                media_types_json=None,
                media_order_json=None,
            )
        ),
    )
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))

    args = IngestApplyDraftArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_apply_draft_handler(args, _build_context())

    assert result["status"] == "failed"
    assert "missing_primary_media" in result["blockers"]
    assert conn.transaction_entries == 1
    assert conn.transaction_exits == 1

    update_kwargs = update_ingest_run.await_args.kwargs
    assert update_kwargs["conn"] is conn
    assert update_kwargs["status"] == tool_handlers.RUN_STATUS_FAILED

    save_kwargs = save_draft_state.await_args.kwargs
    assert save_kwargs["conn"] is conn
    assert save_kwargs["status"] == "failed"
    assert save_kwargs["error_message"] == "Draft has no primary media"


@pytest.mark.asyncio
async def test_sync_processing_run_marks_draft_ready_for_compiled_poster(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    poster_id = "11111111-1111-1111-1111-111111111111"
    run_row = _base_run_row()
    run_row["status"] = "processing"
    run_row["poster_id"] = UUID(poster_id)
    synced_row = dict(run_row)
    synced_row["status"] = "compiled"
    synced_row["event_url"] = tool_handlers._event_url_for_poster(poster_id)  # noqa: SLF001
    conn = _ConnWithTransaction()
    update_ingest_run = AsyncMock(return_value=synced_row)
    save_draft_state = AsyncMock(return_value=None)

    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))
    monkeypatch.setattr(
        draft_repository,
        "fetch_poster_runtime_state",
        AsyncMock(return_value={"status": "compiled"}),
    )
    monkeypatch.setattr(draft_repository, "update_ingest_run", update_ingest_run)
    monkeypatch.setattr(draft_repository, "save_draft_processing_state", save_draft_state)

    result = await tool_handlers._sync_processing_run_from_poster_state(  # noqa: SLF001
        run_row=run_row,
        owner_email=OWNER_EMAIL,
    )

    assert result["status"] == "compiled"
    assert conn.transaction_entries == 1
    assert conn.transaction_exits == 1

    update_kwargs = update_ingest_run.await_args.kwargs
    assert update_kwargs["conn"] is conn

    save_kwargs = save_draft_state.await_args.kwargs
    assert save_kwargs["conn"] is conn
    assert save_kwargs["draft_id"] == UUID(DRAFT_ID)
    assert save_kwargs["user_email"] == OWNER_EMAIL
    assert save_kwargs["run_id"] == str(RUN_ID)
    assert save_kwargs["status"] == tool_handlers.DRAFT_STATUS_READY
    assert save_kwargs["poster_id"] == poster_id
    assert save_kwargs["event_url"] == tool_handlers._event_url_for_poster(poster_id)  # noqa: SLF001
    assert save_kwargs["error_message"] is None


@pytest.mark.asyncio
async def test_save_draft_processing_state_updates_metadata_in_single_query() -> None:
    conn = _DraftUpdateConn()

    await tool_handlers._save_draft_processing_state(  # noqa: SLF001
        draft_id=UUID(DRAFT_ID),
        user_email=OWNER_EMAIL,
        run_id=str(RUN_ID),
        status="processing",
        poster_id="11111111-1111-1111-1111-111111111111",
        event_url="https://localpulse.nl/event/11111111-1111-1111-1111-111111111111/",
        error_message=None,
        conn=conn,
    )

    assert len(conn.calls) == 1
    query, args = conn.calls[0]
    assert "COALESCE(metadata, '{}'::jsonb) || $2::jsonb" in query
    metadata_patch = json.loads(str(args[1]))
    assert metadata_patch == {
        "run_id": str(RUN_ID),
        "poster_id": "11111111-1111-1111-1111-111111111111",
        "event_url": "https://localpulse.nl/event/11111111-1111-1111-1111-111111111111/",
    }


@pytest.mark.asyncio
async def test_publishability_scopes_poster_lookup_to_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = _OwnershipConn(poster_row=None)
    monkeypatch.setattr(_handler_helpers.frontend_db, "pool", _FakePool(conn))
    monkeypatch.setattr(
        draft_repository,
        "_resolve_primary_draft_media",
        AsyncMock(return_value=("image", "owner/poster.jpg")),
    )

    draft_id = UUID(DRAFT_ID)
    result = await tool_handlers._compute_draft_publishability(  # noqa: SLF001
        draft_id=draft_id,
        draft_payload={
            **_draft_row(),
            "metadata": {"poster_id": "11111111-1111-1111-1111-111111111111"},
        },
        user_email=OWNER_EMAIL,
    )

    assert result["ready_for_review"] is False
    assert "poster_not_found" in result["blockers"]
    assert len(conn.calls) == 1
    query, args = conn.calls[0]
    assert "uploaded_by = $2" in query
    assert args == ("11111111-1111-1111-1111-111111111111", OWNER_EMAIL)


@pytest.mark.asyncio
async def test_ingest_validate_vision_result_flags_screenshot_media(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft_row = _draft_row()
    monkeypatch.setattr(
        tool_handlers_ingest,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )

    result = await tool_handlers_ingest.ingest_validate_vision_result_handler(
        IngestValidateVisionResultArgs(
            draft_id=DRAFT_ID,
            directives_version="2026-02-19.1",
            vision_result={"events": [{"title": "Eggshibition"}]},
            media_provenance=[
                {
                    "source_url": "https://example.com/page.png",
                    "retrieval_method": "webpage_screenshot",
                    "is_primary": True,
                }
            ],
            strict_mode=True,
        ),
        _build_context(),
    )

    assert result["ok"] is False
    assert "screenshot_media_disallowed" in result["blockers"]


@pytest.mark.asyncio
async def test_ingest_get_directives_returns_stage0_template_and_system_prompt_receipt() -> None:
    result = await tool_handlers_ingest.ingest_get_directives_handler(
        IngestGetDirectivesArgs(),
        _build_context(),
    )

    assert result["directives_version"] == "2026-02-19.1"
    assert "apply_request_template" in result
    stage0_template = result["apply_request_template"]["stage0_payload"]
    assert stage0_template["research_payload"]["schema_version"] == "1.0"
    assert "prompt_receipts_expected" in result
    keys = [item["prompt_key"] for item in result["prompt_receipts_expected"]]
    assert keys == ["system"]
    assert result["prompt_receipts_required"] is False
    assert result["links"]["onboarding_url"].endswith("/mcp-api")


@pytest.mark.asyncio
async def test_capabilities_get_links_use_mcp_api_route() -> None:
    result = await tool_handlers_capabilities.capabilities_get_handler(
        CapabilitiesGetArgs(),
        _build_context(),
    )

    assert result["links"]["onboarding_url"].endswith("/mcp-api")


@pytest.mark.asyncio
async def test_ingest_validate_apply_request_accepts_golden_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft_row = _draft_row()

    monkeypatch.setattr(
        tool_handlers_ingest,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )

    args = IngestValidateApplyRequestArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=_prompt_receipts(),
    )
    result = await tool_handlers_ingest.ingest_validate_apply_request_handler(
        args, _build_context()
    )

    assert result["ok"] is True
    assert result["can_apply"] is True
    assert result["blockers"] == []
    assert result["media_items_count"] == 1


@pytest.mark.asyncio
async def test_ingest_validate_apply_request_treats_directives_mismatch_as_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft_row = _draft_row()
    monkeypatch.setattr(
        tool_handlers_ingest,
        "_fetch_draft_for_owner",
        AsyncMock(return_value=draft_row),
    )
    monkeypatch.setattr(
        tool_handlers_ingest,
        "fetch_draft_media_rows",
        AsyncMock(
            return_value=[
                {
                    "media_type": "image",
                    "storage_path": "owner/poster.jpg",
                    "preview_path": None,
                    "sort_order": 0,
                    "is_primary": True,
                }
            ]
        ),
    )
    args = IngestValidateApplyRequestArgs(
        draft_id=DRAFT_ID,
        stage0_payload=_stage0_payload(),
        directives_version="2026-02-19.1",
        prompt_receipts=[{"prompt_key": "system", "prompt_hash": "ffffffff"}],
    )
    result = await tool_handlers_ingest.ingest_validate_apply_request_handler(
        args, _build_context()
    )

    assert result["ok"] is True
    assert result["can_apply"] is True
    assert result["blockers"] == []
    assert "directives_profile_mismatch" in result["warnings"]
    assert "directives_profile_mismatch" in result["directive_warnings"]
