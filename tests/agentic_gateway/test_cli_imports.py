from __future__ import annotations

import asyncio
import importlib
import json
import sys
from contextlib import contextmanager
from types import ModuleType
from typing import Iterator

import pytest


class _AsyncpgBlocker(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname: str, path, target=None):  # type: ignore[override]
        if fullname == "asyncpg" or fullname.startswith("asyncpg."):
            raise ModuleNotFoundError("asyncpg blocked for test")
        return None


@contextmanager
def _block_asyncpg() -> Iterator[None]:
    blocker = _AsyncpgBlocker()
    sys.meta_path.insert(0, blocker)
    sys.modules.pop("asyncpg", None)
    try:
        yield
    finally:
        if blocker in sys.meta_path:
            sys.meta_path.remove(blocker)
        sys.modules.pop("asyncpg", None)


def _import_cli_fresh() -> ModuleType:
    sys.modules.pop("apps.agentic_gateway.cli", None)
    return importlib.import_module("apps.agentic_gateway.cli")


def test_cli_import_does_not_require_asyncpg() -> None:
    with _block_asyncpg():
        _import_cli_fresh()


def test_validate_pulse_command_runs_without_asyncpg(capsys: pytest.CaptureFixture[str]) -> None:
    with _block_asyncpg():
        cli = _import_cli_fresh()
        asyncio.run(cli.main_async(["validate-pulse", "--script", "hello"]))
        out = capsys.readouterr().out.strip()
        payload = json.loads(out)
        assert "valid" in payload
