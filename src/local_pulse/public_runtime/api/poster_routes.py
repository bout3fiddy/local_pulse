"""Poster image routes."""

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from local_pulse.public_runtime.api.route_constants import STATIC_CACHE_CONTROL
from local_pulse.public_runtime.config import get_poster_storage_dir
from local_pulse.shared.path_utils import normalize_storage_key

router = APIRouter()

POSTER_STORAGE_DIR = Path(get_poster_storage_dir()).resolve()


async def _try_minio_fallback(safe_key: str) -> Response | None:
    """In local dev, try fetching the file from MinIO (drafts or posters bucket)."""
    endpoint = os.environ.get("AWS_ENDPOINT_URL")
    if not endpoint:
        return None

    import asyncio
    import functools
    import mimetypes

    import boto3
    from botocore.config import Config as BotoConfig

    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=os.environ.get("R2_ACCESS_KEY_ID", "minioadmin"),
        aws_secret_access_key=os.environ.get("R2_SECRET_ACCESS_KEY", "minioadmin"),
        config=BotoConfig(signature_version="s3v4"),
        region_name="us-east-1",
    )

    loop = asyncio.get_event_loop()
    for bucket in ("drafts", "posters"):
        try:
            resp = await loop.run_in_executor(
                None,
                functools.partial(s3.get_object, Bucket=bucket, Key=safe_key),
            )
            body = resp["Body"].read()
            content_type = (
                resp.get("ContentType")
                or mimetypes.guess_type(safe_key)[0]
                or "application/octet-stream"
            )
            return Response(
                content=body,
                media_type=content_type,
                headers={"Cache-Control": STATIC_CACHE_CONTROL},
            )
        except s3.exceptions.NoSuchKey:
            continue
        except Exception:
            continue
    return None


@router.get("/api/posters/{poster_path:path}", response_model=None)
async def get_poster_image(poster_path: str) -> FileResponse | Response:
    """
    Serve poster images from local storage.

    Validates path to prevent traversal and only serves from POSTER_STORAGE_DIR.
    Falls back to MinIO in local dev when file not on disk.
    """
    try:
        safe_key = normalize_storage_key(poster_path)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid poster path") from None

    file_path = (POSTER_STORAGE_DIR / safe_key).resolve()
    # Use is_relative_to() for proper path containment check.
    # startswith() is vulnerable to prefix collision (e.g., /posters vs /posters2)
    if not file_path.is_relative_to(POSTER_STORAGE_DIR):
        raise HTTPException(status_code=400, detail="Invalid poster path")

    if file_path.exists():
        return FileResponse(
            file_path,
            headers={"Cache-Control": STATIC_CACHE_CONTROL},
        )

    # Local dev fallback: proxy from MinIO
    from local_pulse.shared.settings import settings

    if settings.local_mode:
        minio_resp = await _try_minio_fallback(safe_key)
        if minio_resp is not None:
            return minio_resp

    raise HTTPException(status_code=404, detail="Poster not found")
