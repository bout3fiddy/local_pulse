"""Video processing utilities for ingestion."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from apps.shared.settings import settings

logger = logging.getLogger(__name__)


class VideoProcessingError(Exception):
    """Raised when video processing fails."""

    pass


@dataclass(frozen=True)
class VideoProcessingResult:
    transcoded_path: str
    poster_frame_path: str
    duration_seconds: float | None
    width: int | None
    height: int | None


async def _run_command(args: list[str]) -> tuple[str, str]:
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise VideoProcessingError(f"Binary not found: {args[0]}") from exc

    stdout, stderr = await process.communicate()
    stdout_text = stdout.decode("utf-8", errors="ignore") if stdout else ""
    stderr_text = stderr.decode("utf-8", errors="ignore") if stderr else ""

    if process.returncode != 0:
        raise VideoProcessingError(
            f"Command failed ({process.returncode}): {args[0]}\n{stderr_text}"
        )

    return stdout_text, stderr_text


async def transcode_video(input_path: str, output_dir: str) -> str:
    output_path = str(Path(output_dir) / "transcoded.mp4")
    scale_filter = (
        f"scale=w={settings.video_transcode_max_width}:h={settings.video_transcode_max_height}"
        ":force_original_aspect_ratio=decrease"
    )

    args = [
        settings.ffmpeg_path,
        "-y",
        "-i",
        input_path,
        "-vf",
        scale_filter,
        "-c:v",
        "libx264",
        "-preset",
        settings.video_transcode_preset,
        "-crf",
        str(settings.video_transcode_crf),
        "-c:a",
        "aac",
        "-b:a",
        settings.video_transcode_audio_bitrate,
        "-movflags",
        "+faststart",
        output_path,
    ]

    await _run_command(args)
    return output_path


async def extract_poster_frame(input_path: str, output_dir: str) -> str:
    output_path = str(Path(output_dir) / "poster_frame.jpg")
    args = [
        settings.ffmpeg_path,
        "-y",
        "-ss",
        str(settings.video_poster_frame_offset_seconds),
        "-i",
        input_path,
        "-frames:v",
        "1",
        "-q:v",
        "2",
        output_path,
    ]

    await _run_command(args)
    if not Path(output_path).exists():
        logger.warning(
            "Poster frame not generated at %ss; retrying at 0s",
            settings.video_poster_frame_offset_seconds,
        )
        retry_args = [
            settings.ffmpeg_path,
            "-y",
            "-ss",
            "0",
            "-i",
            input_path,
            "-frames:v",
            "1",
            "-q:v",
            "2",
            output_path,
        ]
        await _run_command(retry_args)
        if not Path(output_path).exists():
            raise VideoProcessingError("Failed to extract poster frame")
    return output_path


async def probe_video_metadata(input_path: str) -> dict[str, Any] | None:
    args = [
        settings.ffprobe_path,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        input_path,
    ]

    try:
        stdout, _stderr = await _run_command(args)
    except VideoProcessingError:
        return None

    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return None

    stream = (payload.get("streams") or [{}])[0]
    fmt = payload.get("format") or {}
    duration = fmt.get("duration")

    return {
        "width": stream.get("width"),
        "height": stream.get("height"),
        "duration_seconds": float(duration) if duration is not None else None,
    }
