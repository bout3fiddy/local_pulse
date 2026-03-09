"""Repository for draft-related SQL operations used by MCP ingest.

Concentrates draft status updates, draft media queries, poster state
lookups, and the transactional run+draft persistence used by apply-draft.
"""

import json
import logging
from typing import Any
from uuid import UUID

from local_pulse.mcp.repositories.ingest_run_repository import (
    _raise_mapped_ingest_schema_error,
    update_ingest_run,
)
from local_pulse.mcp.services._handler_helpers import _require_pool
from local_pulse.shared.settings import settings
from local_pulse.shared.status_constants import (
    DRAFT_STATUS_READY,
    POSTER_STATUS_COMPILED,
    POSTER_STATUS_ENRICHED,
    POSTER_STATUS_REJECTED,
)

logger = logging.getLogger(__name__)

PUBLISHABLE_POSTER_STATUSES = {POSTER_STATUS_ENRICHED, POSTER_STATUS_COMPILED}


# ---------------------------------------------------------------------------
# Draft media queries
# ---------------------------------------------------------------------------


async def fetch_draft_media_rows(
    *,
    draft_id: UUID,
    user_email: str,
) -> list[dict[str, Any]]:
    pool = _require_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT m.media_type, m.storage_path, m.preview_path, m.sort_order, m.is_primary
            FROM poster_draft_media m
            JOIN poster_drafts d ON d.id = m.draft_id
            WHERE m.draft_id = $1
              AND d.user_email = $2
            ORDER BY m.is_primary DESC, m.sort_order ASC, m.created_at ASC
            """,
            draft_id,
            user_email,
        )
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Draft processing state
# ---------------------------------------------------------------------------


async def save_draft_processing_state(
    *,
    draft_id: UUID,
    user_email: str,
    run_id: str,
    status: str,
    poster_id: str | None = None,
    event_url: str | None = None,
    error_message: str | None = None,
    conn: Any | None = None,
) -> None:
    metadata_patch: dict[str, Any] = {"run_id": run_id}
    if poster_id:
        metadata_patch["poster_id"] = poster_id
    if event_url:
        metadata_patch["event_url"] = event_url

    query = """
        UPDATE poster_drafts
        SET status = $1,
            metadata = COALESCE(metadata, '{}'::jsonb) || $2::jsonb,
            error_message = $3,
            updated_at = NOW()
        WHERE id = $4
          AND user_email = $5
        RETURNING id
    """

    if conn is not None:
        await conn.fetchrow(
            query,
            status,
            json.dumps(metadata_patch),
            error_message,
            draft_id,
            user_email,
        )
        return

    pool = _require_pool()
    try:
        async with pool.acquire() as owned_conn:
            await owned_conn.fetchrow(
                query,
                status,
                json.dumps(metadata_patch),
                error_message,
                draft_id,
                user_email,
            )
    except Exception as exc:
        _raise_mapped_ingest_schema_error(exc)
        raise


# ---------------------------------------------------------------------------
# Transactional run + draft state persistence
# ---------------------------------------------------------------------------


async def persist_ingest_run_and_draft_state(
    *,
    run_id: UUID,
    owner_email: str,
    run_status: str,
    draft_status: str,
    error_message: str | None,
    blockers: list[str],
    poster_id: str | None = None,
    event_url: str | None = None,
    draft_id: UUID | None = None,
) -> dict[str, Any] | None:
    """Persist run + optional draft state using one transaction boundary."""

    if draft_id is None:
        return await update_ingest_run(
            run_id=run_id,
            owner_email=owner_email,
            status=run_status,
            poster_id=poster_id,
            event_url=event_url,
            error_message=error_message,
            blockers=blockers,
        )

    pool = _require_pool()
    try:
        async with pool.acquire() as conn, conn.transaction():
            updated_row = await update_ingest_run(
                run_id=run_id,
                owner_email=owner_email,
                status=run_status,
                poster_id=poster_id,
                event_url=event_url,
                error_message=error_message,
                blockers=blockers,
                conn=conn,
            )
            await save_draft_processing_state(
                draft_id=draft_id,
                user_email=owner_email,
                run_id=str(run_id),
                status=draft_status,
                poster_id=poster_id,
                event_url=event_url,
                error_message=error_message,
                conn=conn,
            )
    except Exception as exc:
        _raise_mapped_ingest_schema_error(exc)
        raise
    return updated_row


# ---------------------------------------------------------------------------
# Poster runtime state (for processing-run sync)
# ---------------------------------------------------------------------------


async def fetch_poster_runtime_state(
    *,
    poster_id: str,
    owner_email: str,
) -> dict[str, Any] | None:
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                p.poster_id,
                p.status,
                p.failed_reason,
                p.uploaded_by,
                va.is_safe,
                va.rejection_reason
            FROM posters p
            LEFT JOIN vision_analysis va ON va.poster_id = p.poster_id
            WHERE p.poster_id = $1
              AND p.uploaded_by = $2
            LIMIT 1
            """,
            poster_id,
            owner_email,
        )
    return dict(row) if row else None


def event_url_for_poster(poster_id: str) -> str:
    site_url = str(settings.site_url or "").rstrip("/")
    if not site_url:
        return f"/event/{poster_id}/"
    return f"{site_url}/event/{poster_id}/"


# ---------------------------------------------------------------------------
# Processing run sync from poster state
# ---------------------------------------------------------------------------


async def sync_processing_run_from_poster_state(
    *,
    run_row: dict[str, Any],
    owner_email: str,
) -> dict[str, Any]:
    from local_pulse.mcp.repositories.ingest_run_repository import (
        RUN_STATUS_COMPILED,
        RUN_STATUS_FAILED,
        RUN_STATUS_PROCESSING,
        RUN_STATUS_QUEUED,
        RUN_STATUS_REJECTED,
    )

    status = str(run_row.get("status") or "")
    if status not in {RUN_STATUS_QUEUED, RUN_STATUS_PROCESSING}:
        return run_row

    raw_poster_id = run_row.get("poster_id")
    poster_id = str(raw_poster_id) if raw_poster_id else None
    if not poster_id:
        return run_row

    poster_state = await fetch_poster_runtime_state(
        poster_id=poster_id,
        owner_email=owner_email,
    )
    if poster_state is None:
        return run_row

    poster_status = str(poster_state.get("status") or "").strip().lower()
    event_url = event_url_for_poster(poster_id)
    run_id = run_row.get("id")
    if not isinstance(run_id, UUID):
        return run_row

    raw_draft_id = run_row.get("draft_id")
    draft_id: UUID | None = raw_draft_id if isinstance(raw_draft_id, UUID) else None
    if draft_id is None and isinstance(raw_draft_id, str):
        try:
            draft_id = UUID(raw_draft_id)
        except ValueError:
            draft_id = None

    if poster_status in {POSTER_STATUS_ENRICHED, POSTER_STATUS_COMPILED}:
        updated = await persist_ingest_run_and_draft_state(
            run_id=run_id,
            owner_email=owner_email,
            run_status=RUN_STATUS_COMPILED,
            draft_status=DRAFT_STATUS_READY,
            error_message=None,
            blockers=[],
            poster_id=poster_id,
            event_url=event_url,
            draft_id=draft_id,
        )
        return updated or run_row

    if poster_status == "failed":
        error_message = str(poster_state.get("failed_reason") or "Poster processing failed")
        updated = await persist_ingest_run_and_draft_state(
            run_id=run_id,
            owner_email=owner_email,
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message=error_message,
            blockers=[],
            poster_id=poster_id,
            event_url=event_url,
            draft_id=draft_id,
        )
        return updated or run_row

    if poster_status == POSTER_STATUS_REJECTED:
        rejection_reason = str(poster_state.get("rejection_reason") or "Poster rejected")
        updated = await persist_ingest_run_and_draft_state(
            run_id=run_id,
            owner_email=owner_email,
            run_status=RUN_STATUS_REJECTED,
            draft_status="failed",
            error_message=rejection_reason,
            blockers=["prepare_rejected"],
            poster_id=poster_id,
            event_url=event_url,
            draft_id=draft_id,
        )
        return updated or run_row

    return run_row


# ---------------------------------------------------------------------------
# Draft publishability
# ---------------------------------------------------------------------------


async def compute_draft_publishability(
    *,
    draft_id: UUID,
    draft_payload: dict[str, Any],
    user_email: str,
) -> dict[str, Any]:
    from local_pulse.mcp.services.url_builder import build_draft_editor_url

    blockers: list[str] = []
    pool = _require_pool()

    primary_media = await _resolve_primary_draft_media(
        draft_id=draft_id,
        user_email=user_email,
        draft_row=draft_payload,
    )
    has_primary_media = primary_media is not None
    if not has_primary_media:
        blockers.append("missing_primary_media")

    metadata_raw = draft_payload.get("metadata")
    metadata = metadata_raw if isinstance(metadata_raw, dict) else {}
    poster_id = _safe_poster_id_from_metadata(metadata)
    if not poster_id:
        blockers.append("missing_poster_id")
        return {
            "ready_for_review": False,
            "publish_ready": False,
            "blocking_reason": _primary_blocking_reason(blockers),
            "blockers": blockers,
            "poster_id": None,
            "has_primary_media": has_primary_media,
            "owner_review_url": build_draft_editor_url(str(draft_id)),
        }

    async with pool.acquire() as conn:
        poster_row = await conn.fetchrow(
            """
            SELECT poster_id, status
            FROM posters
            WHERE poster_id = $1
              AND uploaded_by = $2
            LIMIT 1
            """,
            poster_id,
            user_email,
        )
    if not poster_row:
        blockers.append("poster_not_found")
    else:
        status = str(poster_row.get("status") or "").strip().lower()
        if status not in PUBLISHABLE_POSTER_STATUSES:
            blockers.append("not_compiled")

    ready_for_review = len(blockers) == 0
    return {
        "ready_for_review": ready_for_review,
        "publish_ready": ready_for_review,
        "blocking_reason": _primary_blocking_reason(blockers),
        "blockers": blockers,
        "poster_id": poster_id,
        "has_primary_media": has_primary_media,
        "owner_review_url": build_draft_editor_url(str(draft_id)),
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _primary_blocking_reason(blockers: list[str]) -> str | None:
    return blockers[0] if blockers else None


def _safe_poster_id_from_metadata(metadata: dict[str, Any]) -> str | None:
    raw_poster_id = metadata.get("poster_id")
    if not isinstance(raw_poster_id, str):
        return None
    stripped = raw_poster_id.strip()
    if not stripped:
        return None
    try:
        return str(UUID(stripped))
    except ValueError:
        return None


async def _resolve_primary_draft_media(
    *,
    draft_id: UUID,
    user_email: str,
    draft_row: dict[str, Any],
) -> tuple[str, str] | None:
    rows = await fetch_draft_media_rows(draft_id=draft_id, user_email=user_email)
    if rows:
        media_type = str(rows[0].get("media_type") or "image")
        storage_path = str(rows[0].get("storage_path") or "").strip()
        if storage_path:
            return media_type, storage_path
    legacy_path = str(draft_row.get("image_storage_path") or "").strip()
    if legacy_path:
        return "image", legacy_path
    return None
