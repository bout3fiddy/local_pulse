"""Tests for StorageWriter destination key formatting."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

import pytest

from apps.ingestion.core import storage_writer as storage_writer_module
from apps.ingestion.core.storage_writer import StorageWriter


class FixedDateTime(datetime):
    @classmethod
    def now(cls) -> "FixedDateTime":
        return cls(2024, 1, 2, 3, 4, 5)


@pytest.mark.asyncio
async def test_store_builds_destination_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storage_writer_module, "datetime", FixedDateTime)

    backend = MagicMock()
    backend.store_file.return_value = "stored/path"

    writer = StorageWriter(backend=backend)
    result = await writer.store("/tmp/poster.png", "abcdef1234567890")

    assert result == "stored/path"
    backend.store_file.assert_called_once_with(
        "/tmp/poster.png",
        "accepted/20240102_030405_abcdef123456.png",
    )
