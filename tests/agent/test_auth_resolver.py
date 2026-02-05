from __future__ import annotations

import json
from pathlib import Path

import pytest

from apps.agent.auth import (
    resolve_codex_credentials,
    resolve_openai_api_key,
    resolve_openrouter_api_key,
)
from apps.agent.settings import AgenticGatewaySettings


@pytest.mark.asyncio
async def test_resolve_openai_api_key_prefers_codex_auth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth_path = tmp_path / "codex"
    auth_path.write_text(
        json.dumps({"OPENAI_API_KEY": "file-key", "tokens": {"access_token": "token"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")

    settings = AgenticGatewaySettings(codex_auth_path=str(auth_path))

    assert await resolve_openai_api_key(settings) == "file-key"


@pytest.mark.asyncio
async def test_resolve_openai_api_key_ignores_codex_token(tmp_path: Path) -> None:
    auth_path = tmp_path / "codex"
    auth_path.write_text(
        json.dumps({"OPENAI_API_KEY": None, "tokens": {"access_token": "token"}}),
        encoding="utf-8",
    )

    settings = AgenticGatewaySettings(codex_auth_path=str(auth_path))

    assert await resolve_openai_api_key(settings) is None


@pytest.mark.asyncio
async def test_resolve_openai_api_key_reads_codex_directory(tmp_path: Path) -> None:
    codex_dir = tmp_path / "codex"
    codex_dir.mkdir()
    (codex_dir / "auth.json").write_text(
        json.dumps({"OPENAI_API_KEY": "file-key"}),
        encoding="utf-8",
    )

    settings = AgenticGatewaySettings(codex_auth_path=str(codex_dir))

    assert await resolve_openai_api_key(settings) == "file-key"


@pytest.mark.asyncio
async def test_resolve_codex_credentials_reads_file(tmp_path: Path) -> None:
    auth_path = tmp_path / "codex"
    auth_path.write_text(
        json.dumps({"tokens": {"access_token": "token", "account_id": "acct"}}),
        encoding="utf-8",
    )

    settings = AgenticGatewaySettings(codex_auth_path=str(auth_path))

    creds = await resolve_codex_credentials(settings)
    assert creds is not None
    assert creds.access_token == "token"
    assert creds.account_id == "acct"


@pytest.mark.asyncio
async def test_resolve_codex_credentials_reads_directory(tmp_path: Path) -> None:
    codex_dir = tmp_path / "codex"
    codex_dir.mkdir()
    (codex_dir / "auth.json").write_text(
        json.dumps({"tokens": {"access_token": "token"}}),
        encoding="utf-8",
    )

    settings = AgenticGatewaySettings(codex_auth_path=str(codex_dir))

    creds = await resolve_codex_credentials(settings)
    assert creds is not None
    assert creds.access_token == "token"
    assert creds.account_id is None


def test_resolve_openrouter_api_key_prefers_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "env-key")

    settings = AgenticGatewaySettings(openrouter_local_agent_key="settings-key")

    assert resolve_openrouter_api_key(settings) == "settings-key"
