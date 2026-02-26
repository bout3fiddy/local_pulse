"""Unit tests for MCP media handlers."""

import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from local_pulse.mcp.protocol.errors import MCPError
from local_pulse.mcp.security.tokens import MCPPrincipal
from local_pulse.mcp.services import tool_handlers_media
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import (
    DraftAttachMediaArgs,
    MediaCommitUploadArgs,
    MediaCreateUploadSessionArgs,
)


class _Acquire:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def __aenter__(self) -> object:
        return self._conn

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _Transaction:
    async def __aenter__(self) -> "_Transaction":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _Pool:
    def __init__(self, *conns: object) -> None:
        self._conns = list(conns)
        self._index = 0

    def acquire(self) -> _Acquire:
        idx = min(self._index, len(self._conns) - 1)
        self._index += 1
        return _Acquire(self._conns[idx])


class _ExecConn:
    def __init__(self, *, fetchrow_result: dict[str, object] | None = None) -> None:
        self.fetchrow_result = fetchrow_result
        self.executed: list[tuple[str, tuple[object, ...]]] = []

    def transaction(self) -> _Transaction:
        return _Transaction()

    async def execute(self, query: str, *args: object) -> None:
        self.executed.append((" ".join(query.split()), args))

    async def fetchrow(self, query: str, *args: object) -> dict[str, object] | None:
        self.executed.append((" ".join(query.split()), args))
        return self.fetchrow_result


class _OwnerConn:
    def __init__(self, owner_exists: bool) -> None:
        self.owner_exists = owner_exists

    async def fetchval(self, _query: str, *_args: object) -> int | None:
        return 1 if self.owner_exists else None


class _CapacityConn:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row

    async def fetchrow(self, _query: str, *_args: object) -> dict[str, object] | None:
        return self.row


class _SessionConn:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row

    async def fetchrow(self, _query: str, *_args: object) -> dict[str, object] | None:
        return self.row


def _principal() -> MCPPrincipal:
    return MCPPrincipal(
        user_id="00000000-0000-0000-0000-000000000101",
        user_email="owner@example.com",
        token_id="00000000-0000-0000-0000-000000000102",
        scope="write",
    )


def _context() -> ToolContext:
    return ToolContext(authorization="Bearer lp_mcp_test", principal=_principal())


@pytest.mark.asyncio
async def test_assert_draft_owner_enforces_ownership() -> None:
    await tool_handlers_media._assert_draft_owner(  # noqa: SLF001
        conn=_OwnerConn(owner_exists=True),
        draft_id=UUID("00000000-0000-0000-0000-000000000201"),
        user_email="owner@example.com",
    )

    with pytest.raises(MCPError) as exc_info:
        await tool_handlers_media._assert_draft_owner(  # noqa: SLF001
            conn=_OwnerConn(owner_exists=False),
            draft_id=UUID("00000000-0000-0000-0000-000000000201"),
            user_email="owner@example.com",
        )
    assert exc_info.value.message == "Draft not found"


@pytest.mark.asyncio
async def test_assert_draft_media_capacity_checks_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool_handlers_media.settings, "max_poster_media_files", 2)
    monkeypatch.setattr(tool_handlers_media.settings, "max_poster_video_files", 1)

    total, videos = await tool_handlers_media._assert_draft_media_capacity(  # noqa: SLF001
        conn=_CapacityConn({"total": 1, "videos": 0}),
        draft_id=UUID("00000000-0000-0000-0000-000000000202"),
        incoming_media_type="image",
    )
    assert (total, videos) == (1, 0)

    with pytest.raises(MCPError) as media_limit:
        await tool_handlers_media._assert_draft_media_capacity(  # noqa: SLF001
            conn=_CapacityConn({"total": 2, "videos": 0}),
            draft_id=UUID("00000000-0000-0000-0000-000000000202"),
            incoming_media_type="image",
        )
    assert media_limit.value.message == "Draft media limit reached"

    with pytest.raises(MCPError) as video_limit:
        await tool_handlers_media._assert_draft_media_capacity(  # noqa: SLF001
            conn=_CapacityConn({"total": 1, "videos": 1}),
            draft_id=UUID("00000000-0000-0000-0000-000000000202"),
            incoming_media_type="video",
        )
    assert video_limit.value.message == "Draft video limit reached"


@pytest.mark.asyncio
async def test_fetch_upload_session_for_user_raises_when_missing() -> None:
    with pytest.raises(MCPError) as exc_info:
        await tool_handlers_media._fetch_upload_session_for_user(  # noqa: SLF001
            conn=_SessionConn(None),
            session_id=UUID("00000000-0000-0000-0000-000000000299"),
            user_id="user-id",
            not_found_message="Upload session not found",
        )
    assert exc_info.value.message == "Upload session not found"


@pytest.mark.asyncio
async def test_media_create_upload_session_handler_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check_conn = _ExecConn()
    insert_conn = _ExecConn()
    monkeypatch.setattr(tool_handlers_media, "_require_pool", lambda: _Pool(check_conn, insert_conn))
    monkeypatch.setattr(tool_handlers_media, "_require_principal", lambda _ctx: _principal())
    monkeypatch.setattr(
        tool_handlers_media,
        "_assert_draft_owner",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        tool_handlers_media,
        "_assert_draft_media_capacity",
        AsyncMock(return_value=(0, 0)),
    )
    monkeypatch.setattr(
        tool_handlers_media,
        "create_signed_upload_storage_url",
        AsyncMock(return_value={"upload_url": "https://upload.test/signed"}),
    )
    monkeypatch.setattr(
        tool_handlers_media,
        "get_mcp_settings",
        lambda: SimpleNamespace(upload_session_ttl_seconds=300),
    )

    generated_ids = iter(
        [
            UUID("00000000-0000-0000-0000-000000000301"),
            UUID("00000000-0000-0000-0000-000000000302"),
        ]
    )
    monkeypatch.setattr(tool_handlers_media, "uuid4", lambda: next(generated_ids))

    args = MediaCreateUploadSessionArgs(
        draft_id="00000000-0000-0000-0000-000000000111",
        media_type="image",
        filename="poster.png",
        content_type="image/png",
        size_bytes=1234,
    )
    result = await tool_handlers_media.media_create_upload_session_handler(args, _context())

    assert result["upload_handle"] == "lp_upload_00000000-0000-0000-0000-000000000302"
    assert result["upload_url"] == "https://upload.test/signed"
    assert result["draft_id"] == args.draft_id
    assert "editor_url" in result
    assert any("INSERT INTO mcp_upload_sessions" in query for query, _ in insert_conn.executed)


@pytest.mark.asyncio
async def test_media_commit_upload_handler_validates_constraints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_row = {
        "status": "created",
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
        "object_path": "owner/path.png",
        "draft_id": UUID("00000000-0000-0000-0000-000000000411"),
        "media_type": "image",
        "expected_size_bytes": 123,
        "expected_mime": "image/png",
        "checksum_sha256": "abc123",
    }
    commit_conn = _ExecConn()
    monkeypatch.setattr(tool_handlers_media, "_require_pool", lambda: _Pool(_ExecConn(), commit_conn))
    monkeypatch.setattr(tool_handlers_media, "_require_principal", lambda _ctx: _principal())
    monkeypatch.setattr(
        tool_handlers_media,
        "_fetch_upload_session_for_user",
        AsyncMock(return_value=session_row),
    )
    monkeypatch.setattr(
        tool_handlers_media,
        "get_storage_object_info",
        AsyncMock(return_value={"size": 123, "mimetype": "image/png"}),
    )

    args = MediaCommitUploadArgs(upload_handle="lp_upload_00000000-0000-0000-0000-000000000501")
    result = await tool_handlers_media.media_commit_upload_handler(args, _context())

    assert result["media_handle"] == "lp_media_00000000-0000-0000-0000-000000000501"
    assert result["draft_id"] == "00000000-0000-0000-0000-000000000411"
    assert any("UPDATE mcp_upload_sessions" in query for query, _ in commit_conn.executed)

    monkeypatch.setattr(
        tool_handlers_media,
        "get_storage_object_info",
        AsyncMock(return_value={"size": 999, "mimetype": "image/png"}),
    )
    with pytest.raises(MCPError) as size_mismatch:
        await tool_handlers_media.media_commit_upload_handler(args, _context())
    assert "size does not match" in size_mismatch.value.message

    monkeypatch.setattr(
        tool_handlers_media,
        "get_storage_object_info",
        AsyncMock(return_value={"size": 123, "mimetype": "video/mp4"}),
    )
    with pytest.raises(MCPError) as mime_mismatch:
        await tool_handlers_media.media_commit_upload_handler(args, _context())
    assert "content_type does not match" in mime_mismatch.value.message

    monkeypatch.setattr(
        tool_handlers_media,
        "get_storage_object_info",
        AsyncMock(return_value={"size": 123, "mimetype": "image/png"}),
    )
    with pytest.raises(MCPError) as checksum_mismatch:
        await tool_handlers_media.media_commit_upload_handler(
            MediaCommitUploadArgs(
                upload_handle="lp_upload_00000000-0000-0000-0000-000000000501",
                checksum_sha256="d" * 32,
            ),
            _context(),
        )
    assert "checksum_sha256 does not match" in checksum_mismatch.value.message


@pytest.mark.asyncio
async def test_drafts_attach_media_handler_success_and_error_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    media_row = {
        "id": UUID("00000000-0000-0000-0000-000000000701"),
        "draft_id": UUID("00000000-0000-0000-0000-000000000702"),
        "media_type": "image",
        "storage_path": "owner/image.png",
        "preview_path": None,
        "sort_order": 3,
        "is_primary": True,
    }
    attach_conn = _ExecConn(fetchrow_result=media_row)
    monkeypatch.setattr(tool_handlers_media, "_require_pool", lambda: _Pool(attach_conn))
    monkeypatch.setattr(tool_handlers_media, "_require_principal", lambda _ctx: _principal())
    monkeypatch.setattr(
        tool_handlers_media,
        "_fetch_upload_session_for_user",
        AsyncMock(
            return_value={
                "status": "committed",
                "draft_id": UUID("00000000-0000-0000-0000-000000000702"),
                "media_type": "image",
                "object_path": "owner/image.png",
                "requested_sort_order": 2,
                "requested_is_primary": True,
            }
        ),
    )
    monkeypatch.setattr(
        tool_handlers_media,
        "_assert_draft_owner",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        tool_handlers_media,
        "_assert_draft_media_capacity",
        AsyncMock(return_value=(2, 0)),
    )

    args = DraftAttachMediaArgs(
        draft_id="00000000-0000-0000-0000-000000000702",
        media_handle="lp_media_00000000-0000-0000-0000-000000000703",
    )
    result = await tool_handlers_media.drafts_attach_media_handler(args, _context())
    assert result["media"]["id"] == "00000000-0000-0000-0000-000000000701"
    assert result["media"]["draft_id"] == "00000000-0000-0000-0000-000000000702"
    assert "editor_url" in result

    monkeypatch.setattr(
        tool_handlers_media,
        "_fetch_upload_session_for_user",
        AsyncMock(
            return_value={
                "status": "created",
                "draft_id": UUID("00000000-0000-0000-0000-000000000702"),
                "media_type": "image",
                "object_path": "owner/image.png",
            }
        ),
    )
    with pytest.raises(MCPError) as not_committed:
        await tool_handlers_media.drafts_attach_media_handler(args, _context())
    assert "not in committed state" in not_committed.value.message

    monkeypatch.setattr(
        tool_handlers_media,
        "_fetch_upload_session_for_user",
        AsyncMock(
            return_value={
                "status": "committed",
                "draft_id": UUID("00000000-0000-0000-0000-000000000799"),
                "media_type": "image",
                "object_path": "owner/image.png",
            }
        ),
    )
    with pytest.raises(MCPError) as wrong_draft:
        await tool_handlers_media.drafts_attach_media_handler(args, _context())
    assert "does not belong to draft_id" in wrong_draft.value.message

    attach_conn.fetchrow_result = None
    monkeypatch.setattr(
        tool_handlers_media,
        "_fetch_upload_session_for_user",
        AsyncMock(
            return_value={
                "status": "committed",
                "draft_id": UUID("00000000-0000-0000-0000-000000000702"),
                "media_type": "image",
                "object_path": "owner/image.png",
            }
        ),
    )
    with pytest.raises(MCPError) as failed_attach:
        await tool_handlers_media.drafts_attach_media_handler(args, _context())
    assert failed_attach.value.message == "Failed to attach media"
