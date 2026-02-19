"""Agent API routes."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import io
import json
import logging
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

import aiofiles
import httpx
from asyncpg import Pool
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from starlette.websockets import WebSocketState

from apps.agent.api.models import (
    ApplyRequest,
    ApplyResponse,
    IngestResponse,
    InstagramMetadata,
    PrepareResponse,
    RunMode,
    RunStatus,
    RunStatusResponse,
)
from apps.agent.api.rate_limiter import RateLimiter
from apps.agent.api.run_registry import RunRegistry
from apps.agent.api.state import (
    get_db_pool,
    get_ingest_rate_limiter,
    get_run_registry,
    get_status_rate_limiter,
)
from apps.agent.pipeline.pi_orchestrator import run_pi_agent
from apps.agent.pipeline.prepared_bundle import (
    ALLOWED_SCRAPER_MODES,
    SCRAPER_MODE_STRUCTURED,
    ApplyResult,
    IncomingMedia,
    PrepareResult,
    apply_prepared_bundle,
    create_temp_dir,
    prepare_bundle,
    remove_dir,
    remove_temp_file,
    write_temp_file,
)
from apps.agent.prompts.system import build_system_prompt
from apps.agent.search.overrides import SearchOverrides
from apps.agent.util.run_artifacts import (
    append_event,
    build_debug_bundle,
    ensure_run_dir_async,
    read_events,
    write_artifact,
)
from apps.ingestion.api.auth import authenticate_token, verify_upload_token
from apps.ingestion.api.requests import UploadRequest
from apps.ingestion.core.video_processor import extract_poster_frame, transcode_video
from apps.shared.constants import (
    MAX_POSTERS_PER_USER,
    MAX_URL_LENGTH,
)
from apps.shared.error_messages import AuthErrorMessages
from apps.shared.http_client import async_http_client, handle_http_error
from apps.shared.image_validator import MAX_IMAGE_SIZE
from apps.shared.settings import settings
from apps.shared.url_validator import URLValidationError, validate_url_safe
from apps.shared.video_validator import ALLOWED_VIDEO_EXTENSIONS

logger = logging.getLogger(__name__)

router = APIRouter()


INSTAGRAM_METADATA_KEYS = (
    "post_url",
    "account_handle",
    "account_url",
    "post_id",
    "timestamp_iso",
    "location_name",
    "location_url",
)

_INGEST_TASKS: set[asyncio.Task[None]] = set()


def _track_ingest_task(task: asyncio.Task[None]) -> None:
    _INGEST_TASKS.add(task)

    def _handle_task_done(completed: asyncio.Task[None]) -> None:
        _INGEST_TASKS.discard(completed)
        try:
            completed.result()
        except Exception as exc:
            logger.exception("Ingest task failed", exc_info=exc)

    task.add_done_callback(_handle_task_done)


def _prefer_agentic_value(agentic_value: Any, user_value: Any) -> Any:
    if agentic_value is None:
        return user_value
    if isinstance(agentic_value, str):
        return agentic_value.strip() or user_value
    if isinstance(agentic_value, list):
        return agentic_value or user_value
    return agentic_value


@dataclass(frozen=True)
class _ResolvedUploadInputs:
    user_provided_urls: list[str] | None
    ticketing_url: str | None
    location_hint: str | None
    venue_place_id: str | None
    extra_context: str | None


@dataclass(frozen=True)
class _ValidatedUploadInputs:
    resolved: _ResolvedUploadInputs
    valid_urls: list[str] | None
    invalid_urls: list[str]
    validated_ticketing_url: str | None
    invalid_ticketing_url: str | None
    validation_errors: list[str]


def _resolve_upload_inputs(
    *,
    agentic_payload: dict[str, Any],
    user_provided_urls: list[str] | None,
    ticketing_url: str | None,
    location_hint: str | None,
    venue_place_id: str | None,
    extra_context: str | None,
) -> _ResolvedUploadInputs:
    return _ResolvedUploadInputs(
        user_provided_urls=_prefer_agentic_value(
            agentic_payload.get("user_provided_urls"),
            user_provided_urls,
        ),
        ticketing_url=_prefer_agentic_value(
            agentic_payload.get("ticketing_url"),
            ticketing_url,
        ),
        location_hint=_prefer_agentic_value(
            agentic_payload.get("location_hint"),
            location_hint,
        ),
        venue_place_id=_prefer_agentic_value(
            agentic_payload.get("venue_place_id"),
            venue_place_id,
        ),
        extra_context=_prefer_agentic_value(
            agentic_payload.get("extra_context"),
            extra_context,
        ),
    )


def _validate_upload_inputs(resolved: _ResolvedUploadInputs) -> _ValidatedUploadInputs:
    upload_payload = {
        "user_provided_urls": resolved.user_provided_urls,
        "location_hint": resolved.location_hint,
        "venue_place_id": resolved.venue_place_id,
        "extra_context": resolved.extra_context,
        "ticketing_url": resolved.ticketing_url,
    }
    validation_errors = _validate_upload_payload(upload_payload)
    valid_urls, invalid_urls = _filter_valid_urls(resolved.user_provided_urls)
    ticketing_validated, invalid_ticketing = _parse_optional_url(resolved.ticketing_url)
    return _ValidatedUploadInputs(
        resolved=resolved,
        valid_urls=valid_urls,
        invalid_urls=invalid_urls,
        validated_ticketing_url=ticketing_validated,
        invalid_ticketing_url=invalid_ticketing,
        validation_errors=validation_errors,
    )


def _is_admin_user_email(email: str | None) -> bool:
    normalized = str(email or "").lower().strip()
    if not normalized:
        return False
    env_admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    if env_admin_email and normalized == env_admin_email:
        return True
    return normalized in settings.analytics_admin_emails


async def _load_latest_tool_output(run_dir: Path, tool_name: str) -> dict[str, Any] | None:
    output_path = run_dir / "tool_outputs" / f"{tool_name}.jsonl"
    if not output_path.exists():
        return None
    try:
        async with aiofiles.open(output_path, encoding="utf-8") as handle:
            raw = await handle.read()
    except OSError as exc:
        logger.warning("Failed to read tool output for %s: %s", tool_name, exc)
        return None
    for line in reversed(raw.splitlines()):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if payload.get("type") != "tool_output" or not payload.get("ok"):
            continue
        result = payload.get("result")
        if isinstance(result, dict):
            return result
    return None


async def _load_prepared_bundle_artifact(run_dir: Path, *, run_id: str) -> dict[str, Any]:
    path = run_dir / "prepared_bundle.json"
    if not path.exists():
        raise HTTPException(status_code=400, detail="Prepared bundle missing; run prepare first")
    try:
        async with aiofiles.open(path, encoding="utf-8") as handle:
            raw = await handle.read()
    except OSError as exc:
        logger.exception("Failed to read prepared bundle artifact", exc_info=exc)
        raise HTTPException(status_code=500, detail="Failed to read prepared bundle") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.exception("Prepared bundle artifact is invalid JSON", exc_info=exc)
        raise HTTPException(status_code=500, detail="Prepared bundle is invalid") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="Prepared bundle is invalid")
    bundle_run_id = payload.get("run_id")
    if bundle_run_id and str(bundle_run_id) != run_id:
        raise HTTPException(status_code=400, detail="Prepared bundle run_id mismatch")
    return payload


async def _enforce_rate_limit(
    limiter: RateLimiter,
    *,
    key: str,
    is_admin: bool = False,
) -> None:
    if is_admin:
        return
    retry_after = await limiter.check(key)
    if retry_after is None:
        return
    headers = {"Retry-After": str(int(retry_after))}
    raise HTTPException(status_code=429, detail="Rate limit exceeded", headers=headers)


def _is_local_mode() -> bool:
    env_value = os.getenv("LOCAL_MODE", "").strip().lower()
    if env_value:
        return env_value in {"1", "true", "yes", "on"}
    return settings.local_mode


async def _enforce_agentic_upload_quota(
    *,
    user_email: str,
    db_pool: Pool,
    is_admin: bool,
) -> None:
    """Enforce the same per-user poster quota as ingestion /upload for agentic Apply/Ingest."""
    if is_admin or _is_local_mode():
        return
    async with db_pool.acquire() as conn:
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM posters WHERE uploaded_by = $1",
            user_email,
        )
    if int(count or 0) >= MAX_POSTERS_PER_USER:
        raise HTTPException(status_code=403, detail=AuthErrorMessages.UPLOAD_LIMIT_REACHED)


async def _authenticate_websocket(websocket: WebSocket) -> str:
    authorization = websocket.headers.get("authorization")
    if not authorization and websocket.query_params.get("token"):
        logger.warning(
            "Websocket token query param is no longer supported; use Authorization header."
        )
    return await authenticate_token(authorization)


def _parse_urls(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400, detail=f"Invalid JSON in user_provided_urls: {exc}"
        ) from exc
    if not isinstance(payload, list):
        raise HTTPException(status_code=400, detail="user_provided_urls must be a JSON array")
    urls = [str(item).strip() for item in payload if str(item).strip()]
    return urls or None


def _parse_search_overrides(raw: str | None) -> SearchOverrides | None:
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400, detail=f"Invalid JSON in search_overrides: {exc}"
        ) from exc
    try:
        return SearchOverrides.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid search_overrides: {exc}") from exc


def _parse_metadata(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON in metadata: {exc}") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="metadata must be a JSON object")
    metadata = InstagramMetadata.model_validate(payload)
    return metadata.model_dump(exclude_none=True)


def _parse_json_object(raw: str | None, *, field_name: str) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON in {field_name}: {exc}") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail=f"{field_name} must be a JSON object")
    return payload


def _parse_string_list(raw: str | None, *, field_name: str) -> list[str] | None:
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = [item.strip() for item in str(raw).split(",") if item.strip()]
    if not isinstance(payload, list):
        raise HTTPException(status_code=400, detail=f"{field_name} must be a JSON array")
    cleaned = [str(item).strip() for item in payload if str(item).strip()]
    return cleaned or None


def _parse_optional_url(raw: str | None) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    value = str(raw).strip()
    if not value:
        return None, None
    if len(value) > MAX_URL_LENGTH:
        return None, value
    try:
        return validate_url_safe(value, allow_local_urls=False), None
    except URLValidationError:
        return None, value


def _infer_media_type(file: UploadFile) -> str:
    filename = (file.filename or "").lower()
    if Path(filename).suffix in ALLOWED_VIDEO_EXTENSIONS:
        return "video"
    content_type = (file.content_type or "").lower()
    if content_type.startswith("video/"):
        return "video"
    if content_type.startswith("image/"):
        return "image"
    return "image"


async def _read_upload_file(file: UploadFile) -> bytes:
    media_type = _infer_media_type(file)
    max_bytes = MAX_IMAGE_SIZE
    if media_type == "video":
        max_bytes = settings.max_video_upload_bytes

    chunk_size = 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Upload exceeds limit of {max_bytes // (1024 * 1024)}MB",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _poster_frame_filename(filename: str | None) -> str:
    stem = Path(filename or "poster").stem or "poster"
    return f"{stem}.jpg"


async def _prepare_pi_agent_media(
    *,
    file_bytes: bytes,
    filename: str,
    content_type: str,
    media_type: str,
) -> tuple[bytes, str, str]:
    if media_type != "video":
        return file_bytes, filename, content_type

    temp_video_path: str | None = None
    temp_dir: str | None = None
    try:
        temp_dir = await create_temp_dir()
        temp_video_path = await write_temp_file(Path(filename).suffix or ".mp4", file_bytes)
        transcoded_path = await transcode_video(temp_video_path, temp_dir)
        poster_frame_path = await extract_poster_frame(transcoded_path, temp_dir)
        async with aiofiles.open(poster_frame_path, "rb") as handle:
            poster_bytes = await handle.read()
    finally:
        await remove_temp_file(temp_video_path)
        await remove_dir(temp_dir)

    return poster_bytes, _poster_frame_filename(filename), "image/jpeg"


async def _generate_agentic_inputs(
    *,
    run_id: str,
    run_dir: Path,
    registry: RunRegistry,
    file_bytes: bytes,
    filename: str,
    content_type: str,
    media_type: str,
    metadata: dict[str, Any] | None,
    user_provided_urls: list[str] | None,
    location_hint: str | None,
    venue_place_id: str | None,
    extra_context: str | None,
    ticketing_url: str | None,
    overrides: SearchOverrides | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    (
        agentic_file_bytes,
        agentic_filename,
        agentic_content_type,
    ) = await _prepare_pi_agent_media(
        file_bytes=file_bytes,
        filename=filename,
        content_type=content_type,
        media_type=media_type,
    )
    system_prompt = build_system_prompt()
    orchestrator_result = await run_pi_agent(
        run_id=run_id,
        file_bytes=agentic_file_bytes,
        filename=agentic_filename,
        content_type=agentic_content_type,
        metadata=metadata,
        user_provided_urls=user_provided_urls,
        location_hint=location_hint,
        venue_place_id=venue_place_id,
        extra_context=extra_context,
        ticketing_url=ticketing_url,
        overrides=overrides,
        output_tool="assemble_ingestion_metadata",
        output_file="inputs.json",
        system_prompt=system_prompt,
        start_event_type="agentic_inputs_started",
    )
    agentic_payload = orchestrator_result.payload
    pre_input_outputs: dict[str, Any] = {"agentic_inputs": agentic_payload}
    vision_tool_output = await _load_latest_tool_output(run_dir, "vision_analyze")
    if vision_tool_output and isinstance(vision_tool_output.get("vision_result"), dict):
        pre_input_outputs["vision_result"] = vision_tool_output
    if orchestrator_result.session_id:
        await registry.update(run_id, session_id=orchestrator_result.session_id)
    await append_event(run_dir, {"type": "agentic_inputs_ready"})
    return agentic_payload, pre_input_outputs


def _filter_valid_urls(urls: list[str] | None) -> tuple[list[str] | None, list[str]]:
    if not urls:
        return None, []
    valid: list[str] = []
    invalid: list[str] = []
    for url in urls:
        if url and len(url) > MAX_URL_LENGTH:
            invalid.append(url)
            continue
        try:
            valid.append(validate_url_safe(url, allow_local_urls=False))
        except URLValidationError as exc:
            invalid.append(url)
            logger.warning("Rejected URL from agentic input: %s (%s)", url, exc)
    return valid or None, invalid


def _validate_upload_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        UploadRequest.model_validate(payload)
    except ValidationError as exc:
        return [
            {"loc": error.get("loc", ()), "msg": error.get("msg", "Invalid value")}
            for error in exc.errors()
        ]
    return []


def _compute_progress(status: RunStatus, events: list[dict[str, Any]] | None) -> int:
    base_progress = {
        "queued": 5,
        "processing": 20,
        "compiling": 70,
        "compiled": 100,
        "failed": 100,
        "duplicate": 100,
        "rejected": 100,
    }
    event_progress = {
        "agentic_inputs_started": 30,
        "agentic_inputs_ready": 45,
        "agentic_inputs_failed": 35,
        "agentic_prepare_started": 30,
        "agentic_prepare_ready": 60,
        "agentic_prepare_failed": 35,
        "prepare_started": 25,
        "prepare_compiled": 90,
        "prepare_duplicate": 100,
        "prepare_rejected": 100,
        "prepare_failed": 100,
        "upload_started": 60,
        "upload_validation_failed": 65,
        "upload_completed": 80,
        "draft_linked": 90,
        "apply_started": 85,
        "apply_completed": 100,
        "apply_duplicate": 100,
        "apply_failed": 100,
        "run_completed": 100,
    }
    progress = base_progress.get(status, 0)
    for event in events or []:
        event_type = event.get("type")
        if event_type in event_progress:
            progress = max(progress, event_progress[event_type])
    return progress


def _build_frontend_url(path: str) -> str:
    base = settings.site_url.rstrip("/")
    path = path if path.startswith("/") else f"/{path}"
    return f"{base}{path}"


def _parse_ws_command_message(message: str) -> dict[str, Any] | None:
    try:
        payload = json.loads(message)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    cmd_type = payload.get("type")
    if cmd_type not in {"cancel", "steer"}:
        return None
    return payload


async def _read_pi_events(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / "pi_events.jsonl"
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    async with aiofiles.open(path, encoding="utf-8") as handle:
        async for line in handle:
            raw = line.strip()
            if not raw:
                continue
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
    return events


async def _poll_run_events(
    *,
    registry: RunRegistry,
    run_id: str,
    run_dir: Path,
) -> AsyncIterator[dict[str, Any]]:
    last_status: str | None = None
    sent_events = 0
    sent_pi_events = 0
    while True:
        current = await registry.get(run_id)
        if not current:
            break
        events = await read_events(run_dir)
        pi_events = await _read_pi_events(run_dir)
        if sent_events < len(events):
            for event in events[sent_events:]:
                sent_events += 1
                yield {
                    "type": "run_event",
                    "run_id": current.run_id,
                    "event": event,
                    "progress": _compute_progress(current.status, events[:sent_events]),
                }
        if sent_pi_events < len(pi_events):
            for event in pi_events[sent_pi_events:]:
                sent_pi_events += 1
                yield {
                    "type": "pi_event",
                    "run_id": current.run_id,
                    "event": event,
                    "progress": _compute_progress(current.status, events),
                }
        if current.status != last_status:
            yield {
                "type": "status",
                "run_id": current.run_id,
                "status": current.status,
                "progress": _compute_progress(current.status, events),
            }
            last_status = current.status
        if (
            current.status in {"compiled", "failed", "duplicate", "rejected"}
            and sent_events >= len(events)
            and sent_pi_events >= len(pi_events)
        ):
            break
        await asyncio.sleep(1)


async def _send_ws_events(
    *,
    websocket: WebSocket,
    registry: RunRegistry,
    run_id: str,
    run_dir: Path,
) -> None:
    async for payload in _poll_run_events(
        registry=registry,
        run_id=run_id,
        run_dir=run_dir,
    ):
        try:
            await websocket.send_json(payload)
        except (WebSocketDisconnect, RuntimeError):
            break


async def _fetch_draft_status(
    *,
    draft_id: str,
    authorization: str | None,
) -> tuple[str | None, dict[str, Any] | None]:
    url = _build_frontend_url(f"/api/drafts/{draft_id}")
    headers = {}
    if authorization:
        headers["Authorization"] = authorization
    try:
        async with async_http_client(timeout=10.0) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            payload = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "Fetch draft status", {"url": url, "draft_id": draft_id})
        return None, None
    return payload.get("status"), payload.get("metadata")


def _build_draft_metadata(
    metadata: dict[str, Any] | None,
    *,
    mode: RunMode,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"source": "agent", "mode": mode}
    if not metadata:
        return payload

    instagram: dict[str, Any] = {}
    for key in INSTAGRAM_METADATA_KEYS:
        value = metadata.get(key)
        if value:
            instagram[key] = value

    if instagram:
        payload["instagram"] = instagram
    return payload


def _redact_metadata_for_artifacts(metadata: dict[str, Any] | None) -> dict[str, Any] | None:
    if not metadata:
        return None
    redacted: dict[str, Any] = {}
    for key in INSTAGRAM_METADATA_KEYS:
        value = metadata.get(key)
        if value:
            redacted[key] = value
    hashtags = metadata.get("hashtags")
    if isinstance(hashtags, list):
        redacted["hashtags_count"] = len([tag for tag in hashtags if tag])
    mentions = metadata.get("mentions")
    if isinstance(mentions, list):
        redacted["mentions_count"] = len([mention for mention in mentions if mention])
    return redacted or None


def _compute_idempotency_key(
    *,
    metadata: dict[str, Any] | None,
    file_bytes: bytes,
) -> str:
    post_url = (metadata or {}).get("post_url") if metadata else None
    account_handle = (metadata or {}).get("account_handle") if metadata else None
    if post_url:
        seed = f"{str(post_url).strip().lower()}|{str(account_handle or '').strip().lower()}"
    else:
        seed = hashlib.sha256(file_bytes).hexdigest()
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


async def _create_draft(
    *,
    metadata: dict[str, Any] | None,
    authorization: str | None,
) -> str:
    url = _build_frontend_url("/api/drafts")
    body: dict[str, Any] = {"status": "uploading"}
    if metadata:
        body["metadata"] = metadata
    headers = {}
    if authorization:
        headers["Authorization"] = authorization
    try:
        async with async_http_client(timeout=20.0) as client:
            response = await client.post(url, json=body, headers=headers)
            response.raise_for_status()
            payload = response.json()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "Create draft", {"url": url})
        raise
    draft_id = payload.get("id")
    if not draft_id:
        raise HTTPException(status_code=502, detail="Draft creation failed: missing id")
    return str(draft_id)


async def _update_draft(
    *,
    draft_id: str,
    status: str | None = None,
    error_message: str | None = None,
    metadata: dict[str, Any] | None = None,
    authorization: str | None,
) -> None:
    url = _build_frontend_url(f"/api/drafts/{draft_id}")
    body: dict[str, Any] = {}
    if status is not None:
        body["status"] = status
    if error_message is not None:
        body["error_message"] = error_message
    if metadata is not None:
        body["metadata"] = metadata
    if not body:
        return
    headers = {}
    if authorization:
        headers["Authorization"] = authorization
    try:
        async with async_http_client(timeout=20.0) as client:
            response = await client.patch(url, json=body, headers=headers)
            response.raise_for_status()
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        handle_http_error(exc, "Update draft", {"url": url, "draft_id": draft_id})
        raise


def _build_prepare_event_payload(
    result: PrepareResult,
    warnings: list[str],
) -> tuple[str, str, dict[str, Any] | None]:
    status = (
        result.status
        if result.status in {"compiled", "duplicate", "rejected", "failed"}
        else "failed"
    )
    event_type = {
        "compiled": "prepare_compiled",
        "duplicate": "prepare_duplicate",
        "rejected": "prepare_rejected",
        "failed": "prepare_failed",
    }.get(status, "prepare_failed")
    payload: dict[str, Any] = {}
    if result.duplicate_of:
        payload["duplicate_of"] = result.duplicate_of
    if warnings:
        payload["warnings"] = warnings
    if result.error_message:
        payload["error"] = result.error_message
    return status, event_type, payload or None


async def _handle_prepare_failure(
    *,
    registry: RunRegistry,
    run_id: str,
    status: str,
    result: PrepareResult,
    draft_id: str | None,
    draft_metadata: dict[str, Any] | None,
    authorization: str | None,
) -> None:
    poster_id = None
    if isinstance(result.duplicate_of, dict):
        poster_id = result.duplicate_of.get("poster_id")
    error_message = result.error_message
    if not error_message:
        error_message = {
            "duplicate": "Duplicate poster detected",
            "rejected": "Content rejected",
            "failed": "Prepare failed",
        }.get(status, "Prepare failed")
    await registry.update(
        run_id,
        status=status,
        poster_id=poster_id,
        error_message=error_message,
    )
    if not draft_id:
        return
    merged_metadata = dict(draft_metadata or {})
    merged_metadata["run_id"] = run_id
    if poster_id:
        merged_metadata["poster_id"] = poster_id
    if result.duplicate_of:
        merged_metadata["duplicate_of"] = result.duplicate_of
    try:
        await _update_draft(
            draft_id=draft_id,
            status="failed",
            error_message=error_message,
            metadata=merged_metadata,
            authorization=authorization,
        )
    except Exception as exc:
        logger.warning("Failed to update draft after prepare failure: %s", exc)


async def _handle_apply_result(
    *,
    registry: RunRegistry,
    run_id: str,
    apply_result: ApplyResult,
    run_dir: Path,
    draft_id: str | None,
    draft_metadata: dict[str, Any] | None,
    prepared_bundle_summary: dict[str, Any] | None,
    authorization: str | None,
) -> None:
    if apply_result.status == "applied":
        await registry.update(
            run_id,
            status="compiled",
            poster_id=apply_result.poster_id,
        )
        await append_event(run_dir, {"type": "apply_completed"})
        if draft_id:
            merged_metadata = dict(draft_metadata or {})
            merged_metadata["run_id"] = run_id
            if apply_result.poster_id:
                merged_metadata["poster_id"] = apply_result.poster_id
            if apply_result.event_url:
                merged_metadata["event_url"] = apply_result.event_url
            if prepared_bundle_summary:
                merged_metadata.update(
                    {
                        "event_title": prepared_bundle_summary.get("title"),
                        "venue_name": prepared_bundle_summary.get("venue_name"),
                    }
                )
            try:
                await _update_draft(
                    draft_id=draft_id,
                    status="ready",
                    metadata=merged_metadata,
                    authorization=authorization,
                )
                await append_event(
                    run_dir, {"type": "draft_linked", "payload": {"draft_id": draft_id}}
                )
            except Exception as exc:
                logger.warning("Failed to update draft after apply: %s", exc)
        return

    if apply_result.status == "duplicate_existing":
        await registry.update(
            run_id,
            status="duplicate",
            poster_id=apply_result.existing_poster_id,
        )
        await append_event(
            run_dir,
            {
                "type": "apply_duplicate",
                "payload": {"poster_id": apply_result.existing_poster_id},
            },
        )
        if draft_id:
            merged_metadata = dict(draft_metadata or {})
            merged_metadata["run_id"] = run_id
            if apply_result.existing_poster_id:
                merged_metadata["poster_id"] = apply_result.existing_poster_id
            if apply_result.event_url:
                merged_metadata["event_url"] = apply_result.event_url
            try:
                await _update_draft(
                    draft_id=draft_id,
                    status="failed",
                    error_message="Duplicate poster detected",
                    metadata=merged_metadata,
                    authorization=authorization,
                )
            except Exception as exc:
                logger.warning("Failed to update draft after duplicate apply: %s", exc)
        return

    error_message = "Apply failed"
    if apply_result.errors:
        error_message = "; ".join([str(error) for error in apply_result.errors])
    await registry.update(run_id, status="failed", error_message=error_message)
    await append_event(
        run_dir,
        {"type": "apply_failed", "payload": {"errors": apply_result.errors}},
    )
    if draft_id:
        try:
            await _update_draft(
                draft_id=draft_id,
                status="failed",
                error_message=error_message,
                authorization=authorization,
            )
        except Exception as exc:
            logger.warning("Failed to update draft after apply failure: %s", exc)


async def _run_ingest(
    *,
    registry: RunRegistry,
    run_id: str,
    file_bytes: bytes,
    filename: str,
    content_type: str,
    media_type: str,
    mode: RunMode,
    user_provided_urls: list[str] | None,
    metadata: dict[str, Any] | None,
    overrides: SearchOverrides | None,
    location_hint: str | None,
    venue_place_id: str | None,
    extra_context: str | None,
    ticketing_url: str | None,
    draft_id: str | None,
    draft_metadata: dict[str, Any] | None,
    authorization: str | None,
    db_pool: Pool,
    user_email: str,
) -> None:
    run_dir: Path | None = None

    async def _fail_run(
        error_message: str,
        *,
        event_type: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        try:
            await registry.update(run_id, status="failed", error_message=error_message)
        except Exception as exc:
            logger.warning("Failed to update run status: %s", exc)
        if run_dir:
            try:
                await append_event(
                    run_dir,
                    {"type": event_type, "payload": payload or {"error": error_message}},
                )
            except Exception as exc:
                logger.warning("Failed to append failure event: %s", exc)
        if draft_id:
            try:
                await _update_draft(
                    draft_id=draft_id,
                    status="failed",
                    error_message=error_message,
                    authorization=authorization,
                )
            except Exception as draft_exc:
                logger.warning("Failed to update draft status: %s", draft_exc)

    try:
        await registry.update(run_id, status="processing")
        run_dir = await ensure_run_dir_async(run_id)
        await append_event(run_dir, {"type": "prepare_started"})
        if draft_id:
            try:
                await _update_draft(
                    draft_id=draft_id,
                    status="processing",
                    authorization=authorization,
                )
            except Exception as exc:
                logger.warning("Failed to set draft processing status: %s", exc)

        if mode != "agentic":
            await _fail_run(
                "Only agentic mode is supported",
                event_type="prepare_failed",
                payload={"mode": mode},
            )
            return

        agentic_payload: dict[str, Any] = {}
        pre_input_outputs: dict[str, Any] | None = None
        try:
            agentic_payload, pre_input_outputs = await _generate_agentic_inputs(
                run_id=run_id,
                run_dir=run_dir,
                registry=registry,
                file_bytes=file_bytes,
                filename=filename,
                content_type=content_type,
                media_type=media_type,
                metadata=metadata,
                user_provided_urls=user_provided_urls,
                location_hint=location_hint,
                venue_place_id=venue_place_id,
                extra_context=extra_context,
                ticketing_url=ticketing_url,
                overrides=overrides,
            )
        except Exception as exc:
            error_message = f"Agentic input generation failed: {exc}"
            logger.warning(error_message)
            await _fail_run(error_message, event_type="agentic_inputs_failed")
            return

        resolved_inputs = _resolve_upload_inputs(
            agentic_payload=agentic_payload,
            user_provided_urls=user_provided_urls,
            ticketing_url=ticketing_url,
            location_hint=location_hint,
            venue_place_id=venue_place_id,
            extra_context=extra_context,
        )
        validated_inputs = _validate_upload_inputs(resolved_inputs)
        if validated_inputs.validation_errors:
            await _fail_run(
                "Invalid upload fields",
                event_type="prepare_failed",
                payload={"errors": validated_inputs.validation_errors},
            )
            return

        warnings: list[str] = []
        if validated_inputs.invalid_urls:
            warnings.append(f"Filtered invalid URLs: {', '.join(validated_inputs.invalid_urls)}")
            await append_event(
                run_dir,
                {
                    "type": "input_url_validation_failed",
                    "payload": {"invalid_urls": validated_inputs.invalid_urls},
                },
            )
        if validated_inputs.invalid_ticketing_url:
            warnings.append(
                f"Filtered invalid ticketing URL: {validated_inputs.invalid_ticketing_url}"
            )

        primary_media = IncomingMedia(
            filename=filename,
            content_type=content_type,
            media_type=media_type,
            content=file_bytes,
            sort_order=0,
            is_primary=True,
        )

        result: PrepareResult = await prepare_bundle(
            run_id=run_id,
            primary_media=primary_media,
            additional_media=[],
            user_provided_urls=validated_inputs.valid_urls,
            ticketing_url=validated_inputs.validated_ticketing_url,
            location_hint=resolved_inputs.location_hint,
            venue_place_id=resolved_inputs.venue_place_id,
            extra_context=resolved_inputs.extra_context,
            metadata=metadata,
            pre_input_outputs=pre_input_outputs,
            budgets=None,
            scraper_mode=SCRAPER_MODE_STRUCTURED,
            allow_server_scraping=False,
            enrichment_providers=None,
            force_prepare=False,
            dedupe_on_prepare=False,
            db_pool=db_pool,
        )

        warnings.extend(result.warnings)
        if result.status == "compiled" and result.prepared_bundle is None:
            await _fail_run("Prepared bundle missing", event_type="prepare_failed")
            return

        if result.prepared_bundle is not None:
            await write_artifact(
                run_dir,
                "prepared_bundle.json",
                result.prepared_bundle,
                artifact_kind="prepared_bundle",
            )
        if result.prepared_bundle_summary is not None:
            await write_artifact(
                run_dir,
                "prepared_bundle_summary.json",
                result.prepared_bundle_summary,
                artifact_kind="prepared_bundle_summary",
            )

        status, event_type, payload = _build_prepare_event_payload(result, warnings)
        await append_event(run_dir, {"type": event_type, "payload": payload})

        if status != "compiled":
            await _handle_prepare_failure(
                registry=registry,
                run_id=run_id,
                status=status,
                result=result,
                draft_id=draft_id,
                draft_metadata=draft_metadata,
                authorization=authorization,
            )
            return

        await registry.update(run_id, status="compiling")
        await append_event(run_dir, {"type": "apply_started"})
        apply_result: ApplyResult = await apply_prepared_bundle(
            prepared_bundle=result.prepared_bundle or {},
            run_id=run_id,
            user_email=user_email,
            publish=False,
            force_create=False,
            final_pulse_script=None,
            final_overrides=None,
            db_pool=db_pool,
        )

        await _handle_apply_result(
            registry=registry,
            run_id=run_id,
            apply_result=apply_result,
            run_dir=run_dir,
            draft_id=draft_id,
            draft_metadata=draft_metadata,
            prepared_bundle_summary=result.prepared_bundle_summary,
            authorization=authorization,
        )

        await write_artifact(
            run_dir,
            "apply_result.json",
            {
                "status": apply_result.status,
                "poster_id": apply_result.poster_id,
                "event_url": apply_result.event_url,
                "existing_poster_id": apply_result.existing_poster_id,
                "applied_at": apply_result.applied_at,
                "errors": apply_result.errors,
            },
            artifact_kind="apply_result",
        )
        return
    except Exception as exc:
        error_message = f"Ingest run failed: {exc}"
        logger.exception("Unhandled ingest failure", exc_info=exc)
        await _fail_run(error_message, event_type="run_failed")


@router.post("/api/agentic/ingest", response_model=IngestResponse)
async def ingest(
    file: Annotated[UploadFile, File(...)],
    registry: Annotated[RunRegistry, Depends(get_run_registry)],
    limiter: Annotated[RateLimiter, Depends(get_ingest_rate_limiter)],
    db_pool: Annotated[Pool, Depends(get_db_pool)],
    _user_email: Annotated[str, Depends(verify_upload_token)],
    mode: Annotated[RunMode, Form()] = "agentic",
    draft_id: Annotated[str | None, Form()] = None,
    user_provided_urls: Annotated[str | None, Form()] = None,
    metadata: Annotated[str | None, Form()] = None,
    search_overrides: Annotated[str | None, Form()] = None,
    location_hint: Annotated[str | None, Form()] = None,
    venue_place_id: Annotated[str | None, Form()] = None,
    extra_context: Annotated[str | None, Form()] = None,
    ticketing_url: Annotated[str | None, Form()] = None,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> IngestResponse:
    is_admin = _is_admin_user_email(_user_email)
    await _enforce_rate_limit(
        limiter,
        key=_user_email,
        is_admin=is_admin,
    )
    urls, invalid_urls = _filter_valid_urls(_parse_urls(user_provided_urls))
    metadata_payload = _parse_metadata(metadata)
    overrides = _parse_search_overrides(search_overrides)
    media_type = _infer_media_type(file)
    file_bytes = await _read_upload_file(file)
    if not file_bytes:
        raise HTTPException(status_code=400, detail="File is required")
    filename = file.filename or "poster"
    content_type = file.content_type or "application/octet-stream"

    draft_metadata = _build_draft_metadata(metadata_payload, mode=mode)

    idempotency_key = _compute_idempotency_key(
        metadata=metadata_payload,
        file_bytes=file_bytes,
    )
    record, created = await registry.create_or_get_run(
        mode=mode,
        draft_id=draft_id,
        owner_email=_user_email,
        idempotency_key=idempotency_key,
    )
    if not created:
        if record.run_dir:
            await append_event(
                Path(record.run_dir),
                {"type": "idempotency_hit", "payload": {"run_id": record.run_id}},
            )
        response_draft_id = record.draft_id or draft_id
        if response_draft_id:
            merged_metadata = dict(draft_metadata)
            merged_metadata["run_id"] = record.run_id
            if record.poster_id:
                merged_metadata["poster_id"] = record.poster_id
            try:
                await _update_draft(
                    draft_id=response_draft_id,
                    metadata=merged_metadata,
                    authorization=authorization,
                )
            except Exception as exc:
                logger.warning("Failed to update draft after idempotency hit: %s", exc)
        return IngestResponse(
            run_id=record.run_id,
            status=record.status,
            draft_id=response_draft_id,
            mode=record.mode,
            idempotency_hit=True,
        )

    try:
        await _enforce_agentic_upload_quota(
            user_email=_user_email,
            db_pool=db_pool,
            is_admin=is_admin,
        )
    except HTTPException as exc:
        # Preserve idempotency semantics: we already created a run record, but we
        # don't want to start any pipeline work when the user is over quota.
        await registry.update(record.run_id, status="failed", error_message=str(exc.detail))
        raise

    try:
        if not draft_id:
            draft_id = await _create_draft(
                metadata=draft_metadata,
                authorization=authorization,
            )
            await registry.update(record.run_id, draft_id=draft_id)
        run_dir = await ensure_run_dir_async(record.run_id)
        await write_artifact(
            run_dir,
            "ingest_request.json",
            {
                "mode": mode,
                "draft_id": draft_id,
                "idempotency_key": idempotency_key,
                "user_provided_urls": urls or [],
                "invalid_user_provided_urls": invalid_urls,
                "metadata": _redact_metadata_for_artifacts(metadata_payload),
                "search_overrides": overrides.model_dump() if overrides else None,
                "location_hint": location_hint,
                "venue_place_id": venue_place_id,
                "extra_context": extra_context,
                "ticketing_url": ticketing_url,
            },
            artifact_kind="ingest_request",
        )
        if invalid_urls:
            await append_event(
                run_dir,
                {
                    "type": "input_url_validation_failed",
                    "payload": {"invalid_urls": invalid_urls},
                },
            )
    except Exception as exc:
        error_message = f"Ingest initialization failed: {exc}"
        logger.exception("Failed to initialize ingest run", exc_info=exc)
        await registry.update(record.run_id, status="failed", error_message=error_message)
        raise HTTPException(status_code=500, detail="Failed to start ingest run") from exc

    task = asyncio.create_task(
        _run_ingest(
            registry=registry,
            run_id=record.run_id,
            file_bytes=file_bytes,
            filename=filename,
            content_type=content_type,
            media_type=media_type,
            mode=mode,
            user_provided_urls=urls,
            metadata=metadata_payload,
            overrides=overrides,
            location_hint=location_hint,
            venue_place_id=venue_place_id,
            extra_context=extra_context,
            ticketing_url=ticketing_url,
            draft_id=draft_id,
            draft_metadata=draft_metadata,
            authorization=authorization,
            db_pool=db_pool,
            user_email=_user_email,
        )
    )
    _track_ingest_task(task)

    return IngestResponse(
        run_id=record.run_id,
        status=record.status,
        draft_id=draft_id,
        mode=mode,
        idempotency_hit=False,
    )


@router.post("/api/agentic/prepare", response_model=PrepareResponse)
async def prepare(
    file: Annotated[UploadFile, File(...)],
    registry: Annotated[RunRegistry, Depends(get_run_registry)],
    limiter: Annotated[RateLimiter, Depends(get_ingest_rate_limiter)],
    db_pool: Annotated[Pool, Depends(get_db_pool)],
    _user_email: Annotated[str, Depends(verify_upload_token)],
    *,
    mode: Annotated[RunMode, Form()] = "agentic",
    user_provided_urls: Annotated[str | None, Form()] = None,
    metadata: Annotated[str | None, Form()] = None,
    pre_input: Annotated[str | None, Form()] = None,
    search_overrides: Annotated[str | None, Form()] = None,
    budgets: Annotated[str | None, Form()] = None,
    scraper_mode: Annotated[str | None, Form()] = None,
    enrichment_providers: Annotated[str | None, Form()] = None,
    force_prepare: Annotated[bool, Form()] = False,
    location_hint: Annotated[str | None, Form()] = None,
    venue_place_id: Annotated[str | None, Form()] = None,
    extra_context: Annotated[str | None, Form()] = None,
    ticketing_url: Annotated[str | None, Form()] = None,
) -> PrepareResponse:
    is_admin = _is_admin_user_email(_user_email)
    await _enforce_rate_limit(
        limiter,
        key=_user_email,
        is_admin=is_admin,
    )
    urls, _ = _filter_valid_urls(_parse_urls(user_provided_urls))
    metadata_payload = _parse_metadata(metadata)
    overrides = _parse_search_overrides(search_overrides)
    pre_input_payload = _parse_json_object(pre_input, field_name="pre_input")
    budgets_payload = _parse_json_object(budgets, field_name="budgets")
    providers_list = _parse_string_list(enrichment_providers, field_name="enrichment_providers")

    resolved_scraper_mode = (scraper_mode or SCRAPER_MODE_STRUCTURED).strip().lower()
    if resolved_scraper_mode not in ALLOWED_SCRAPER_MODES:
        raise HTTPException(status_code=400, detail="Invalid scraper_mode")

    file_bytes = await _read_upload_file(file)
    if not file_bytes:
        raise HTTPException(status_code=400, detail="File is required")
    filename = file.filename or "poster"
    content_type = file.content_type or "application/octet-stream"

    record = await registry.create_run(mode=mode, draft_id=None, owner_email=_user_email)
    run_id = record.run_id
    run_dir = await ensure_run_dir_async(run_id)
    await write_artifact(
        run_dir,
        "prepare_request.json",
        {
            "mode": mode,
            "user_provided_urls": urls or [],
            "metadata": _redact_metadata_for_artifacts(metadata_payload),
            "pre_input": pre_input_payload,
            "search_overrides": overrides.model_dump() if overrides else None,
            "budgets": budgets_payload,
            "scraper_mode": resolved_scraper_mode,
            "enrichment_providers": providers_list or [],
            "force_prepare": force_prepare,
            "location_hint": location_hint,
            "venue_place_id": venue_place_id,
            "extra_context": extra_context,
            "ticketing_url": ticketing_url,
        },
        artifact_kind="prepare_request",
    )
    await registry.update(run_id, status="processing")
    await append_event(run_dir, {"type": "prepare_started"})

    if mode != "agentic":
        error_message = "Only agentic mode is supported"
        await registry.update(run_id, status="failed", error_message=error_message)
        await append_event(
            run_dir,
            {"type": "prepare_failed", "payload": {"error": error_message, "mode": mode}},
        )
        raise HTTPException(status_code=400, detail=error_message)

    agentic_payload: dict[str, Any] = {}
    pre_input_outputs: dict[str, Any] | None = None
    try:
        if pre_input_payload:
            agentic_payload = pre_input_payload
            pre_input_outputs = {"agentic_inputs": agentic_payload}
            await write_artifact(
                run_dir,
                "inputs.json",
                agentic_payload,
                artifact_kind="inputs",
            )
            await append_event(run_dir, {"type": "agentic_inputs_ready"})
        else:
            media_type = _infer_media_type(file)
            agentic_payload, pre_input_outputs = await _generate_agentic_inputs(
                run_id=run_id,
                run_dir=run_dir,
                registry=registry,
                file_bytes=file_bytes,
                filename=filename,
                content_type=content_type,
                media_type=media_type,
                metadata=metadata_payload,
                user_provided_urls=urls,
                location_hint=location_hint,
                venue_place_id=venue_place_id,
                extra_context=extra_context,
                ticketing_url=ticketing_url,
                overrides=overrides,
            )
    except Exception as exc:
        error_message = f"Agentic input generation failed: {exc}"
        await registry.update(run_id, status="failed", error_message=error_message)
        await append_event(
            run_dir,
            {"type": "agentic_inputs_failed", "payload": {"error": error_message}},
        )
        await append_event(run_dir, {"type": "prepare_failed", "payload": {"error": error_message}})
        return PrepareResponse(
            run_id=run_id,
            status="failed",
            duplicate_of=None,
            prepared_bundle=None,
            prepared_bundle_summary=None,
            staged_media_path=None,
            warnings=[],
            error_message=error_message,
        )

    resolved_inputs = _resolve_upload_inputs(
        agentic_payload=agentic_payload,
        user_provided_urls=urls,
        ticketing_url=ticketing_url,
        location_hint=location_hint,
        venue_place_id=venue_place_id,
        extra_context=extra_context,
    )
    validated_inputs = _validate_upload_inputs(resolved_inputs)
    if validated_inputs.validation_errors:
        error_message = "Invalid upload fields"
        await registry.update(run_id, status="failed", error_message=error_message)
        await append_event(
            run_dir,
            {"type": "prepare_failed", "payload": {"errors": validated_inputs.validation_errors}},
        )
        return PrepareResponse(
            run_id=run_id,
            status="failed",
            duplicate_of=None,
            prepared_bundle=None,
            prepared_bundle_summary=None,
            staged_media_path=None,
            warnings=[],
            error_message=error_message,
        )

    warnings: list[str] = []
    if validated_inputs.invalid_urls:
        warnings.append(f"Filtered invalid URLs: {', '.join(validated_inputs.invalid_urls)}")
        await append_event(
            run_dir,
            {
                "type": "input_url_validation_failed",
                "payload": {"invalid_urls": validated_inputs.invalid_urls},
            },
        )
    if validated_inputs.invalid_ticketing_url:
        warnings.append(f"Filtered invalid ticketing URL: {validated_inputs.invalid_ticketing_url}")

    primary_media = IncomingMedia(
        filename=filename,
        content_type=content_type,
        media_type=_infer_media_type(file),
        content=file_bytes,
        sort_order=0,
        is_primary=True,
    )

    result: PrepareResult = await prepare_bundle(
        run_id=run_id,
        primary_media=primary_media,
        additional_media=[],
        user_provided_urls=validated_inputs.valid_urls,
        ticketing_url=validated_inputs.validated_ticketing_url,
        location_hint=resolved_inputs.location_hint,
        venue_place_id=resolved_inputs.venue_place_id,
        extra_context=resolved_inputs.extra_context,
        metadata=metadata_payload,
        pre_input_outputs=pre_input_outputs,
        budgets=budgets_payload,
        scraper_mode=resolved_scraper_mode,
        allow_server_scraping=False,
        enrichment_providers=set(providers_list) if providers_list else None,
        force_prepare=force_prepare,
        dedupe_on_prepare=False,
        db_pool=db_pool,
    )

    warnings.extend(result.warnings)
    if result.status == "compiled" and result.prepared_bundle is None:
        error_message = "Prepared bundle missing"
        await registry.update(run_id, status="failed", error_message=error_message)
        await append_event(run_dir, {"type": "prepare_failed", "payload": {"error": error_message}})
        return PrepareResponse(
            run_id=run_id,
            status="failed",
            duplicate_of=None,
            prepared_bundle=None,
            prepared_bundle_summary=None,
            staged_media_path=None,
            warnings=warnings,
            error_message=error_message,
        )

    if result.prepared_bundle is not None:
        await write_artifact(
            run_dir,
            "prepared_bundle.json",
            result.prepared_bundle,
            artifact_kind="prepared_bundle",
        )
    if result.prepared_bundle_summary is not None:
        await write_artifact(
            run_dir,
            "prepared_bundle_summary.json",
            result.prepared_bundle_summary,
            artifact_kind="prepared_bundle_summary",
        )

    status, event_type, payload = _build_prepare_event_payload(result, warnings)
    await append_event(run_dir, {"type": event_type, "payload": payload})
    await registry.update(run_id, status=status, error_message=result.error_message)

    return PrepareResponse(
        run_id=run_id,
        status=status,
        duplicate_of=result.duplicate_of,
        prepared_bundle=result.prepared_bundle,
        prepared_bundle_summary=result.prepared_bundle_summary,
        staged_media_path=result.staged_media_path,
        warnings=warnings,
        error_message=result.error_message,
    )


@router.post("/api/agentic/apply", response_model=ApplyResponse)
async def apply(
    payload: ApplyRequest,
    registry: Annotated[RunRegistry, Depends(get_run_registry)],
    limiter: Annotated[RateLimiter, Depends(get_ingest_rate_limiter)],
    db_pool: Annotated[Pool, Depends(get_db_pool)],
    _user_email: Annotated[str, Depends(verify_upload_token)],
) -> ApplyResponse:
    is_admin = _is_admin_user_email(_user_email)
    await _enforce_rate_limit(
        limiter,
        key=_user_email,
        is_admin=is_admin,
    )
    run_id = payload.run_id
    record = await registry.get(run_id)
    if not record:
        raise HTTPException(status_code=404, detail="Run not found")
    if record.owner_email != _user_email:
        raise HTTPException(status_code=403, detail="Run access forbidden")
    await _enforce_agentic_upload_quota(
        user_email=_user_email,
        db_pool=db_pool,
        is_admin=is_admin,
    )
    try:
        run_dir = await ensure_run_dir_async(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await write_artifact(
        run_dir,
        "apply_request.json",
        {
            "run_id": run_id,
            "publish": payload.publish,
            "force_create": payload.force_create,
            "final_overrides": payload.final_overrides,
        },
        artifact_kind="apply_request",
    )
    await append_event(run_dir, {"type": "apply_started"})

    prepared_bundle = await _load_prepared_bundle_artifact(run_dir, run_id=run_id)
    result: ApplyResult = await apply_prepared_bundle(
        prepared_bundle=prepared_bundle,
        run_id=run_id,
        user_email=_user_email,
        publish=payload.publish,
        force_create=payload.force_create,
        final_pulse_script=payload.final_pulse_script,
        final_overrides=payload.final_overrides,
        db_pool=db_pool,
    )

    status = result.status
    if status == "applied":
        await registry.update(run_id, status="compiled", poster_id=result.poster_id)
        await append_event(run_dir, {"type": "apply_completed"})
    elif status == "duplicate_existing":
        await registry.update(run_id, status="duplicate")
        await append_event(
            run_dir,
            {"type": "apply_duplicate", "payload": {"poster_id": result.existing_poster_id}},
        )
    else:
        await registry.update(run_id, status="failed", error_message="Apply failed")
        await append_event(run_dir, {"type": "apply_failed", "payload": {"errors": result.errors}})

    await write_artifact(
        run_dir,
        "apply_result.json",
        {
            "status": result.status,
            "poster_id": result.poster_id,
            "event_url": result.event_url,
            "existing_poster_id": result.existing_poster_id,
            "applied_at": result.applied_at,
            "errors": result.errors,
        },
        artifact_kind="apply_result",
    )

    return ApplyResponse(
        status=result.status,
        poster_id=result.poster_id,
        event_url=result.event_url,
        existing_poster_id=result.existing_poster_id,
        applied_at=result.applied_at,
        errors=result.errors,
    )


@router.get("/api/agentic/runs/{run_id}", response_model=RunStatusResponse)
async def get_run_status(
    run_id: UUID,
    registry: Annotated[RunRegistry, Depends(get_run_registry)],
    limiter: Annotated[RateLimiter, Depends(get_status_rate_limiter)],
    _user_email: Annotated[str, Depends(verify_upload_token)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> RunStatusResponse:
    await _enforce_rate_limit(
        limiter,
        key=_user_email,
        is_admin=_is_admin_user_email(_user_email),
    )
    record = await registry.get(str(run_id))
    if not record:
        raise HTTPException(status_code=404, detail="Run not found")
    if record.owner_email != _user_email:
        raise HTTPException(status_code=403, detail="Run access forbidden")
    draft_status = None
    draft_metadata = None
    if record.draft_id:
        draft_status, draft_metadata = await _fetch_draft_status(
            draft_id=record.draft_id,
            authorization=authorization,
        )
    progress = None
    if record.run_dir:
        events = await read_events(Path(record.run_dir))
        progress = _compute_progress(record.status, events)
    payload = record.to_dict()
    payload.pop("owner_email", None)
    payload["progress"] = progress if progress is not None else _compute_progress(record.status, [])
    payload["draft_status"] = draft_status
    payload["draft_metadata"] = draft_metadata
    return RunStatusResponse(**payload)


@router.get("/api/agentic/runs/{run_id}/events")
async def stream_events(
    run_id: UUID,
    registry: Annotated[RunRegistry, Depends(get_run_registry)],
    limiter: Annotated[RateLimiter, Depends(get_status_rate_limiter)],
    _user_email: Annotated[str, Depends(verify_upload_token)],
) -> StreamingResponse:
    await _enforce_rate_limit(
        limiter,
        key=_user_email,
        is_admin=_is_admin_user_email(_user_email),
    )
    record = await registry.get(str(run_id))
    if not record or not record.run_dir:
        raise HTTPException(status_code=404, detail="Run not found")
    if record.owner_email != _user_email:
        raise HTTPException(status_code=403, detail="Run access forbidden")

    async def event_stream() -> Any:
        run_dir = Path(record.run_dir)
        async for payload in _poll_run_events(
            registry=registry,
            run_id=str(run_id),
            run_dir=run_dir,
        ):
            yield f"data: {json.dumps(payload)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.websocket("/api/agentic/runs/{run_id}/events/ws")
async def stream_events_ws(
    websocket: WebSocket,
    run_id: UUID,
    registry: Annotated[RunRegistry, Depends(get_run_registry)],
    limiter: Annotated[RateLimiter, Depends(get_status_rate_limiter)],
) -> None:
    try:
        user_email = await _authenticate_websocket(websocket)
        await _enforce_rate_limit(
            limiter,
            key=user_email,
            is_admin=_is_admin_user_email(user_email),
        )
    except HTTPException:
        await websocket.close(code=1008)
        return
    except Exception:
        await websocket.close(code=1011)
        return

    record = await registry.get(str(run_id))
    if not record or not record.run_dir:
        await websocket.close(code=1008)
        return
    if record.owner_email != user_email:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    run_dir = Path(record.run_dir)

    async def receive_commands() -> None:
        while True:
            try:
                message = await websocket.receive_text()
            except WebSocketDisconnect:
                break
            payload = _parse_ws_command_message(message)
            if payload is None:
                continue
            try:
                await append_event(
                    run_dir,
                    {"type": "ws_command", "payload": payload},
                )
            except Exception as exc:
                logger.warning("Failed to append websocket command event: %s", exc)

    command_task = asyncio.create_task(receive_commands())

    try:
        await _send_ws_events(
            websocket=websocket,
            registry=registry,
            run_id=str(run_id),
            run_dir=run_dir,
        )
    finally:
        command_task.cancel()
        try:
            await command_task
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.exception("Websocket command task crashed", exc_info=exc)
        if {
            websocket.application_state,
            websocket.client_state,
        }.isdisjoint({WebSocketState.DISCONNECTED}):
            with contextlib.suppress(RuntimeError):
                await websocket.close()


@router.get("/api/agentic/runs/{run_id}/debug-bundle")
async def download_debug_bundle(
    run_id: UUID,
    registry: Annotated[RunRegistry, Depends(get_run_registry)],
    limiter: Annotated[RateLimiter, Depends(get_status_rate_limiter)],
    _user_email: Annotated[str, Depends(verify_upload_token)],
) -> StreamingResponse:
    await _enforce_rate_limit(
        limiter,
        key=_user_email,
        is_admin=_is_admin_user_email(_user_email),
    )
    if settings.environment.lower() == "production":
        raise HTTPException(status_code=403, detail="Debug bundles are disabled in production")
    record = await registry.get(str(run_id))
    if not record or not record.run_dir:
        raise HTTPException(status_code=404, detail="Run not found")
    if record.owner_email != _user_email:
        raise HTTPException(status_code=403, detail="Run access forbidden")
    bundle_bytes = await asyncio.to_thread(build_debug_bundle, Path(record.run_dir))
    headers = {"Content-Disposition": f'attachment; filename="agentic-run-{run_id}.zip"'}
    return StreamingResponse(
        io.BytesIO(bundle_bytes),
        media_type="application/zip",
        headers=headers,
    )
