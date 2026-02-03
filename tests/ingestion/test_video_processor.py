from __future__ import annotations

from pathlib import Path

import pytest

from apps.ingestion.core import video_processor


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
