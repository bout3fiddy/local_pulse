"""Additional unit tests for MCP tool handler helper branches."""

from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.mcp.protocol.errors import MCPError  # noqa: E402
from local_pulse.mcp.repositories import draft_repository, ingest_run_repository  # noqa: E402
from local_pulse.mcp.services import (  # noqa: E402
    ingest_apply_service,
    ingest_policy,
    tool_handlers,
    tool_handlers_drafts,
    tool_handlers_links,
)
from local_pulse.shared.url_validator import URLValidationError  # noqa: E402
from local_pulse.mcp.tools.registry import ToolContext  # noqa: E402


class _Acquire:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def __aenter__(self) -> object:
        return self._conn

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _Transaction:
    async def __aenter__(self) -> _Transaction:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _Conn:
    def __init__(self, *, fetchrow_result: dict[str, object] | None = None) -> None:
        self.fetchrow_result = fetchrow_result
        self.fetchrow_calls: list[tuple[str, tuple[object, ...]]] = []
        self.execute_calls: list[tuple[str, tuple[object, ...]]] = []

    def transaction(self) -> _Transaction:
        return _Transaction()

    async def fetchrow(self, query: str, *args: object) -> dict[str, object] | None:
        self.fetchrow_calls.append((" ".join(query.split()), args))
        return self.fetchrow_result

    async def execute(self, query: str, *args: object) -> None:
        self.execute_calls.append((" ".join(query.split()), args))


class _Pool:
    def __init__(self, *conns: object) -> None:
        self._conns = list(conns)
        self._index = 0

    def acquire(self) -> _Acquire:
        idx = min(self._index, len(self._conns) - 1)
        self._index += 1
        return _Acquire(self._conns[idx])


def _research_payload() -> SimpleNamespace:
    return SimpleNamespace(
        sources=[
            SimpleNamespace(
                url="https://example.com/event",
                source_type="event",
                evidence_snippets=["line-a", "line-b"],
            ),
            SimpleNamespace(
                url="https://example.com/tickets",
                source_type="ticketing",
                evidence_snippets=["line-b"],
            ),
        ],
        selection=SimpleNamespace(
            event_page_url="https://example.com/event",
            location_hint="Amsterdam",
            ticketing_url="https://example.com/tickets",
        ),
        ingestion_metadata=SimpleNamespace(
            ticketing_url="https://example.com/tickets",
            user_provided_urls=["https://example.com/event", "https://example.com/venue"],
        ),
    )


def test_research_helpers_cover_context_urls_and_blockers() -> None:
    payload = _research_payload()

    context = tool_handlers._build_research_context(payload)  # noqa: SLF001
    urls = tool_handlers._extract_research_urls(payload)  # noqa: SLF001
    blockers = tool_handlers._build_research_blockers(  # noqa: SLF001
        SimpleNamespace(
            sources=[],
            selection=SimpleNamespace(event_page_url="javascript:alert(1)"),
        )
    )

    assert context.startswith("Research payload")
    assert "event_page_url=https://example.com/event" in context
    assert "line-a" in context
    assert urls == [
        "https://example.com/event",
        "https://example.com/tickets",
        "https://example.com/venue",
    ]
    assert set(blockers) == {
        "invalid_research_payload",
        "missing_event_source",
        "unsafe_source_url",
    }


def test_prompt_receipt_and_fix_suggestion_helpers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ingest_policy,
        "cached_ingest_directives_payload",
        lambda: {"prompt_bundle": "not-a-dict"},
    )
    assert tool_handlers._expected_prompt_hashes() == {}  # noqa: SLF001

    bundle = {"system": {"hash": "  HASH-ABC  "}}
    expected_receipts = tool_handlers._prompt_receipts_expected_from_bundle(bundle)  # noqa: SLF001
    ignored_receipts = tool_handlers._prompt_receipts_expected_from_bundle({"system": {}})  # noqa: SLF001
    assert expected_receipts == [{"prompt_key": "system", "prompt_hash": "hash-abc"}]
    assert ignored_receipts == []

    suggestions = tool_handlers._build_apply_fix_suggestions(  # noqa: SLF001
        blockers=[
            "invalid_research_payload",
            "missing_event_source",
            "unsafe_source_url",
            "missing_vision_events",
            "invalid_vision_result_schema",
            "insufficient_vision_evidence",
            "screenshot_media_disallowed",
            "vision_source_not_event_related",
            "missing_primary_media",
            "invalid_media_items",
            "prepare_failed_invalid_media",
            "prepare_failed_vision",
            "prepare_rejected",
            "prepare_duplicate",
            "apply_duplicate_existing",
            "apply_failed_compile",
            "apply_failed_verifier",
            "apply_failed_invalid_media",
        ]
    )
    assert any("research_payload" in suggestion for suggestion in suggestions)
    assert any("source_type='event'" in suggestion for suggestion in suggestions)
    assert any("poster/photo assets" in suggestion for suggestion in suggestions)


def test_stage0_hint_helpers_cover_empty_and_truncated_inputs() -> None:
    missing_events = tool_handlers._extract_stage0_dedupe_hints("not-a-dict")  # noqa: SLF001
    non_mapping_events = tool_handlers._extract_stage0_dedupe_hints({"events": [1, 2, 3]})  # noqa: SLF001
    no_hint = tool_handlers._build_dedupe_venue_city_hint(  # noqa: SLF001
        stage0_venue_city=None,
        location_hint="  ",
    )
    long_hint = tool_handlers._build_dedupe_venue_city_hint(  # noqa: SLF001
        stage0_venue_city="x" * (tool_handlers.MAX_VENUE_NAME_LENGTH + 5),
        location_hint=None,
    )

    assert all(value is None for value in missing_events.values())
    assert all(value is None for value in non_mapping_events.values())
    assert no_hint is None
    assert long_hint is not None
    assert len(long_hint) == tool_handlers.MAX_VENUE_NAME_LENGTH


@pytest.mark.asyncio
async def test_storage_uri_parsing_and_signed_read_url_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValueError, match="start with r2://"):
        tool_handlers._parse_storage_uri("gs://bucket/object")  # noqa: SLF001
    with pytest.raises(ValueError, match="missing object path"):
        tool_handlers._parse_storage_uri("r2://bucket")  # noqa: SLF001
    with pytest.raises(ValueError, match="missing bucket"):
        tool_handlers._parse_storage_uri("r2:///object")  # noqa: SLF001

    bucket, object_path = tool_handlers._parse_storage_uri(  # noqa: SLF001
        "r2://drafts/path/to/object.jpg"
    )
    assert bucket == "drafts"
    assert object_path == "path/to/object.jpg"

    monkeypatch.setattr(
        ingest_apply_service,
        "create_signed_storage_url",
        AsyncMock(return_value="https://signed.example/object"),
    )
    monkeypatch.setattr(ingest_apply_service, "validate_url_safe", lambda url: url)
    monkeypatch.setattr(ingest_apply_service.settings, "drafts_bucket_name", "drafts")

    assert await tool_handlers._create_draft_media_read_url("https://cdn.test/object.jpg") == (  # noqa: SLF001
        "https://cdn.test/object.jpg"
    )
    r2_signed = await tool_handlers._create_draft_media_read_url(  # noqa: SLF001
        "r2://drafts/object.jpg"
    )
    plain_path_signed = await tool_handlers._create_draft_media_read_url("folder/object.jpg")  # noqa: SLF001
    assert r2_signed == "https://signed.example/object"
    assert plain_path_signed == "https://signed.example/object"

    monkeypatch.setattr(ingest_apply_service.settings, "drafts_bucket_name", None)
    with pytest.raises(ValueError, match="bucket is not configured"):
        await tool_handlers._create_draft_media_read_url("folder/object.jpg")  # noqa: SLF001


@pytest.mark.asyncio
async def test_signed_read_url_rejects_localhost_http_sources() -> None:
    with pytest.raises(URLValidationError, match="restricted"):
        await tool_handlers._create_draft_media_read_url("http://127.0.0.1/internal.jpg")  # noqa: SLF001


@pytest.mark.asyncio
async def test_build_ingestion_upload_inputs_handles_empty_and_valid_media(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty = await tool_handlers._build_ingestion_upload_inputs(media_specs=[])  # noqa: SLF001
    assert empty.primary_file is None
    assert empty.additional_files == []

    blank_path_inputs = await tool_handlers._build_ingestion_upload_inputs(  # noqa: SLF001
        media_specs=[
            tool_handlers.DraftMediaSpec(
                media_type="image",
                storage_path="  ",
                sort_order=0,
                is_primary=True,
            )
        ]
    )
    assert blank_path_inputs.primary_file is None

    monkeypatch.setattr(
        ingest_apply_service,
        "_download_draft_media_bytes",
        AsyncMock(side_effect=[b"first", b"second"]),
    )
    resolved = await tool_handlers._build_ingestion_upload_inputs(  # noqa: SLF001
        media_specs=[
            tool_handlers.DraftMediaSpec(
                media_type="image",
                storage_path="r2://drafts/no-extension",
                sort_order="bad",  # type: ignore[arg-type]
                is_primary=False,
            ),
            tool_handlers.DraftMediaSpec(
                media_type="video",
                storage_path="r2://drafts/video.mp4",
                sort_order=5,
                is_primary=True,
            ),
        ]
    )
    assert resolved.primary_file is not None
    assert resolved.primary_media_type == "video"
    assert resolved.primary_sort_order == 5
    assert len(resolved.additional_files) == 1
    assert resolved.additional_files[0].filename.endswith(".jpg")
    assert resolved.media_types_json == '["image"]'
    assert resolved.media_order_json == "[0]"


@pytest.mark.asyncio
async def test_compute_draft_publishability_covers_missing_and_not_compiled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(draft_repository, "_require_pool", lambda: object())
    monkeypatch.setattr(
        draft_repository,
        "_resolve_primary_draft_media",
        AsyncMock(return_value=None),
    )
    missing = await tool_handlers._compute_draft_publishability(  # noqa: SLF001
        draft_id=UUID("00000000-0000-0000-0000-000000000901"),
        draft_payload={"metadata": {}},
        user_email="owner@example.com",
    )
    assert missing["has_primary_media"] is False
    assert missing["blockers"] == ["missing_primary_media", "missing_poster_id"]

    conn = _Conn(fetchrow_result={"poster_id": "p-1", "status": "processing"})
    monkeypatch.setattr(draft_repository, "_require_pool", lambda: _Pool(conn))
    monkeypatch.setattr(
        draft_repository,
        "_resolve_primary_draft_media",
        AsyncMock(return_value=("image", "r2://drafts/poster.jpg")),
    )
    not_compiled = await tool_handlers._compute_draft_publishability(  # noqa: SLF001
        draft_id=UUID("00000000-0000-0000-0000-000000000902"),
        draft_payload={"metadata": {"poster_id": "00000000-0000-0000-0000-000000000903"}},
        user_email="owner@example.com",
    )
    assert not_compiled["has_primary_media"] is True
    assert "not_compiled" in not_compiled["blockers"]


def test_upload_filename_compact_and_client_writable_status_guard() -> None:
    filename_with_ext = tool_handlers._upload_filename_for_media(  # noqa: SLF001
        "r2://drafts/asset.png",
        media_type="image",
        index=0,
    )
    filename_without_ext = tool_handlers._upload_filename_for_media(  # noqa: SLF001
        "r2://drafts/video-asset",
        media_type="video",
        index=1,
    )
    compact = tool_handlers_drafts._draft_compact(  # noqa: SLF001
        {
            "id": "draft-1",
            "status": "processing",
            "location_hint": "AMS",
            "updated_at": "2026-02-26T00:00:00Z",
            "editor_url": "https://example.com/draft/1",
        }
    )

    assert filename_with_ext == "asset.png"
    assert filename_without_ext.endswith(".mp4")
    assert compact["id"] == "draft-1"
    assert compact["editor_url"].endswith("/1")

    with pytest.raises(MCPError) as exc_info:
        tool_handlers_drafts._ensure_client_writable_status("ready")  # noqa: SLF001
    assert "server-managed" in exc_info.value.message
    tool_handlers_drafts._ensure_client_writable_status("processing")  # noqa: SLF001


@pytest.mark.asyncio
async def test_ingest_run_store_update_and_wrapper_helpers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = UUID("00000000-0000-0000-0000-000000001001")
    draft_id = UUID("00000000-0000-0000-0000-000000001002")
    row = {
        "id": run_id,
        "draft_id": draft_id,
        "owner_email": "owner@example.com",
        "status": tool_handlers.RUN_STATUS_QUEUED,
        "poster_id": None,
        "event_url": None,
        "error_message": None,
        "blockers": [],
        "idempotency_key": None,
        "created_at": None,
        "updated_at": None,
    }
    conn = _Conn(fetchrow_result=row)
    store = tool_handlers.IngestRunStore(pool=_Pool(conn))

    via_conn = await store.update(
        run_id=run_id,
        owner_email="owner@example.com",
        updates={"status": tool_handlers.RUN_STATUS_PROCESSING, "blockers": ["b1"]},
        conn=conn,
    )
    via_pool = await store.update(
        run_id=run_id,
        owner_email="owner@example.com",
        updates={"status": tool_handlers.RUN_STATUS_COMPILED},
        conn=None,
    )
    assert via_conn is not None
    assert via_pool is not None

    with_conn = await store._fetch_with_optional_conn(  # noqa: SLF001
        run_id=run_id,
        owner_email="owner@example.com",
        conn=conn,
    )
    assert with_conn is not None

    monkeypatch.setattr(store, "fetch_for_owner", AsyncMock(return_value={"ok": True}))
    without_conn = await store._fetch_with_optional_conn(  # noqa: SLF001
        run_id=run_id,
        owner_email="owner@example.com",
        conn=None,
    )
    assert without_conn == {"ok": True}

    fake_store = SimpleNamespace(
        fetch_for_owner=AsyncMock(return_value={"id": "row"}),
        fetch_by_idempotency=AsyncMock(return_value={"id": "idem"}),
        create=AsyncMock(return_value={"id": "created"}),
        update=AsyncMock(return_value={"id": "updated"}),
    )
    monkeypatch.setattr(ingest_run_repository, "_ingest_run_store", lambda: fake_store)
    assert await tool_handlers._fetch_ingest_run_for_owner(  # noqa: SLF001
        run_id=run_id,
        owner_email="owner@example.com",
    ) == {"id": "row"}
    assert await tool_handlers._fetch_ingest_run_by_idempotency(  # noqa: SLF001
        draft_id=draft_id,
        owner_email="owner@example.com",
        idempotency_key="idem-key",
    ) == {"id": "idem"}
    assert await tool_handlers._create_ingest_run(  # noqa: SLF001
        draft_id=draft_id,
        owner_email="owner@example.com",
        idempotency_key="idem-key",
    ) == {"id": "created"}
    assert await tool_handlers._update_ingest_run(  # noqa: SLF001
        run_id=run_id,
        owner_email="owner@example.com",
        status=tool_handlers.RUN_STATUS_FAILED,
        blockers=["x"],
    ) == {"id": "updated"}


@pytest.mark.asyncio
async def test_state_persistence_system_error_and_links_helpers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = _Conn(fetchrow_result={"id": "ok"})
    monkeypatch.setattr(draft_repository, "_require_pool", lambda: _Pool(conn))
    await tool_handlers._save_draft_processing_state(  # noqa: SLF001
        draft_id=UUID("00000000-0000-0000-0000-000000001101"),
        user_email="owner@example.com",
        run_id="run-1",
        status="processing",
        poster_id="poster-1",
        event_url="https://example.com/event/1",
        error_message=None,
    )
    assert conn.fetchrow_calls

    monkeypatch.setattr(
        draft_repository,
        "update_ingest_run",
        AsyncMock(return_value={"status": "queued"}),
    )
    no_draft_id = await tool_handlers._persist_ingest_run_and_draft_state(  # noqa: SLF001
        run_id=UUID("00000000-0000-0000-0000-000000001102"),
        owner_email="owner@example.com",
        run_status=tool_handlers.RUN_STATUS_QUEUED,
        draft_status="processing",
        error_message=None,
        blockers=[],
        draft_id=None,
    )
    assert no_draft_id == {"status": "queued"}

    tx_conn = _Conn(fetchrow_result={"status": "compiled"})
    monkeypatch.setattr(draft_repository, "_require_pool", lambda: _Pool(tx_conn))
    monkeypatch.setattr(
        draft_repository,
        "update_ingest_run",
        AsyncMock(return_value={"status": "compiled"}),
    )
    monkeypatch.setattr(
        draft_repository, "save_draft_processing_state", AsyncMock(return_value=None)
    )
    with_draft_id = await tool_handlers._persist_ingest_run_and_draft_state(  # noqa: SLF001
        run_id=UUID("00000000-0000-0000-0000-000000001103"),
        owner_email="owner@example.com",
        run_status=tool_handlers.RUN_STATUS_COMPILED,
        draft_status="ready",
        error_message=None,
        blockers=[],
        draft_id=UUID("00000000-0000-0000-0000-000000001104"),
    )
    assert with_draft_id == {"status": "compiled"}

    monkeypatch.setattr(draft_repository.settings, "site_url", "")
    assert tool_handlers._event_url_for_poster("poster-1") == "/event/poster-1/"  # noqa: SLF001
    monkeypatch.setattr(draft_repository.settings, "site_url", "https://localpulse.nl/")
    assert (
        tool_handlers._event_url_for_poster("poster-2") == "https://localpulse.nl/event/poster-2/"
    )  # noqa: SLF001

    assert tool_handlers._caller_blockers_for_ingestion_http_error(  # noqa: SLF001
        status_code=tool_handlers.HTTP_STATUS_BAD_REQUEST,
        detail="metadata invalid",
    ) == ["invalid_research_payload"]
    assert tool_handlers._caller_blockers_for_ingestion_http_error(  # noqa: SLF001
        status_code=tool_handlers.HTTP_STATUS_BAD_REQUEST,
        detail="media file missing",
    ) == ["invalid_media_items"]
    assert (
        tool_handlers._caller_blockers_for_ingestion_http_error(  # noqa: SLF001
            status_code=500,
            detail="anything",
        )
        == []
    )

    assert (
        tool_handlers._infer_system_error_code(  # noqa: SLF001
            status=tool_handlers.RUN_STATUS_FAILED,
            blockers=[],
            error_message="OpenAI Codex error: model provider config invalid",
        )
        == "runtime_model_config"
    )
    assert (
        tool_handlers._infer_system_error_code(  # noqa: SLF001
            status=tool_handlers.RUN_STATUS_FAILED,
            blockers=[],
            error_message="API key is required for pi_provider",
        )
        == "runtime_model_auth"
    )
    assert (
        tool_handlers._infer_system_error_code(  # noqa: SLF001
            status=tool_handlers.RUN_STATUS_FAILED,
            blockers=[],
            error_message="agent pipeline unavailable",
        )
        == "runtime_pipeline_unavailable"
    )
    assert (
        tool_handlers._infer_system_error_code(  # noqa: SLF001
            status=tool_handlers.RUN_STATUS_FAILED,
            blockers=[],
            error_message="database unavailable",
        )
        == "runtime_database_unavailable"
    )
    assert (
        tool_handlers._infer_system_error_code(  # noqa: SLF001
            status=tool_handlers.RUN_STATUS_FAILED,
            blockers=["missing_primary_media"],
            error_message="runtime",
        )
        is None
    )

    response = tool_handlers._build_ingest_response(  # noqa: SLF001
        run_payload={
            "run_id": "run-1",
            "draft_id": "draft-1",
            "status": tool_handlers.RUN_STATUS_FAILED,
            "blockers": "not-a-list",
            "error_message": "",
            "terminal": False,
        },
        editor_url="https://example.com/editor",
        publish_ready=False,
        idempotency_hit=False,
    )
    assert response["blockers"] == []
    assert response["system_error_code"] == "ingest_runtime_failure"

    relative = await tool_handlers_links.links_open_handler(  # noqa: SLF001
        SimpleNamespace(url="/mcp-api"),
        ToolContext(authorization=None, principal=None),
    )
    external = await tool_handlers_links.links_open_handler(  # noqa: SLF001
        SimpleNamespace(url="https://example.com"),
        ToolContext(authorization=None, principal=None),
    )
    assert relative["source"] == "relative"
    assert external["source"] == "external"
    with pytest.raises(MCPError):
        await tool_handlers_links.links_open_handler(  # noqa: SLF001
            SimpleNamespace(url="javascript:alert(1)"),
            ToolContext(authorization=None, principal=None),
        )
