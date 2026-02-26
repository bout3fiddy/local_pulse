"""Shared fixtures for MCP service tests."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def mcp_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Create MCP test client with DB connect/disconnect patched out."""

    monkeypatch.setenv("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/db")

    from local_pulse.public_runtime.database import db as frontend_db

    monkeypatch.setattr(frontend_db, "connect", AsyncMock(return_value=None))
    monkeypatch.setattr(frontend_db, "disconnect", AsyncMock(return_value=None))

    if "local_pulse.mcp.main" in sys.modules:
        monkeypatch.delitem(sys.modules, "local_pulse.mcp.main")

    module = importlib.import_module("local_pulse.mcp.main")
    with TestClient(module.app, raise_server_exceptions=False) as client:
        yield client
