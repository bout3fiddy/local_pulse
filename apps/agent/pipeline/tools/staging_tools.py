from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from apps.agent.pipeline.prepared_bundle import (
    _stage_key,
    _staged_storage_path,
    _staging_backend,
)
from apps.agent.util.run_artifacts import run_root
from apps.shared.path_utils import validate_path_component

RUN_ID_FULL_LENGTH = 36


def _resolve_run_id_prefix(run_id: str) -> str:
    if not validate_path_component(run_id):
        raise ValueError("Invalid run_id")
    root = run_root()
    if not root.exists() or len(run_id) >= RUN_ID_FULL_LENGTH:
        return run_id
    matches = [
        path.name for path in root.iterdir() if path.is_dir() and path.name.startswith(run_id)
    ]
    return matches[0] if len(matches) == 1 else run_id


async def stage_media(
    *,
    file_path: str,
    run_id: str,
    suffix: str | None = None,
    preview_path: str | None = None,
    preview_suffix: str | None = None,
) -> dict[str, Any]:
    if not file_path:
        raise ValueError("file_path is required")
    if not run_id:
        raise ValueError("run_id is required")

    resolved_run_id = _resolve_run_id_prefix(run_id)
    backend, prefix = _staging_backend()
    resolved_suffix = suffix or (Path(file_path).suffix or ".jpg")

    destination_key = _stage_key(prefix, resolved_run_id, resolved_suffix)
    stored_path = await asyncio.to_thread(backend.store_file, file_path, destination_key)
    staged_path = _staged_storage_path(
        backend,
        destination_key=destination_key,
        stored_path=str(stored_path),
    )

    payload: dict[str, Any] = {
        "storage_path": staged_path,
        "destination_key": destination_key,
        "stored_path": str(stored_path),
    }

    if preview_path:
        resolved_preview_suffix = preview_suffix or (Path(preview_path).suffix or ".jpg")
        preview_key = _stage_key(prefix, resolved_run_id, resolved_preview_suffix)
        stored_preview_path = await asyncio.to_thread(backend.store_file, preview_path, preview_key)
        preview_storage_path = _staged_storage_path(
            backend,
            destination_key=preview_key,
            stored_path=str(stored_preview_path),
        )
        payload.update(
            {
                "preview_storage_path": preview_storage_path,
                "preview_destination_key": preview_key,
                "preview_stored_path": str(stored_preview_path),
            }
        )

    return payload


__all__ = ["stage_media"]
