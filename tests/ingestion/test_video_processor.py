from __future__ import annotations

from pathlib import Path

import pytest

from local_pulse.ingestion.core import video_processor


@pytest.mark.asyncio
async def test_extract_poster_frame_retries_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    async def fake_run_command(args: list[str]) -> tuple[str, str]:
        calls.append(args)
        if len(calls) == 2:
            output_path = Path(args[-1])
            output_path.write_bytes(b"frame")
        return "", ""

    monkeypatch.setattr(video_processor, "_run_command", fake_run_command)

    input_path = tmp_path / "input.mp4"
    input_path.write_bytes(b"video")

    output_path = await video_processor.extract_poster_frame(
        str(input_path), str(tmp_path)
    )

    assert Path(output_path).exists()
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_probe_video_metadata_returns_none_on_command_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_run_command(args: list[str]) -> tuple[str, str]:  # noqa: ARG001
        raise video_processor.VideoProcessingError("failed")

    monkeypatch.setattr(video_processor, "_run_command", fake_run_command)

    result = await video_processor.probe_video_metadata("input.mp4")
    assert result is None


@pytest.mark.asyncio
async def test_probe_video_metadata_returns_none_for_invalid_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_run_command(args: list[str]) -> tuple[str, str]:  # noqa: ARG001
        return "not-json", ""

    monkeypatch.setattr(video_processor, "_run_command", fake_run_command)

    result = await video_processor.probe_video_metadata("input.mp4")
    assert result is None
