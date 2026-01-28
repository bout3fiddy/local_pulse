from __future__ import annotations

import importlib.util
import os
import sys
import time
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local" / "stream_pi_logs.py"
spec = importlib.util.spec_from_file_location("stream_pi_logs", MODULE_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError("Failed to load stream_pi_logs module spec")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
_should_include_run = module._should_include_run


def _touch(path: Path, mtime: float) -> None:
    path.write_text("{}", encoding="utf-8")
    os.utime(path, (mtime, mtime))


def test_should_include_run_respects_start_time(tmp_path: Path) -> None:
    events = tmp_path / "pi_events.jsonl"
    start_time = time.time()
    _touch(events, start_time - 10)
    assert _should_include_run(events, start_time, include_existing=False) is False

    _touch(events, start_time + 1)
    assert _should_include_run(events, start_time, include_existing=False) is True


def test_should_include_run_include_existing(tmp_path: Path) -> None:
    events = tmp_path / "pi_events.jsonl"
    _touch(events, time.time() - 100)
    assert _should_include_run(events, time.time(), include_existing=True) is True
