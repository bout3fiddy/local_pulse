"""Resolve API keys for agent runtime providers."""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from apps.agent.settings import AgenticGatewaySettings


def _normalize_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


@dataclass(frozen=True)
class CodexCredentials:
    access_token: str
    account_id: str | None = None


def _resolve_codex_path(settings: AgenticGatewaySettings) -> Path | None:
    raw_path = settings.codex_auth_path
    if raw_path is None:
        return None
    if isinstance(raw_path, str) and not raw_path.strip():
        return None
    resolved = raw_path if isinstance(raw_path, Path) else Path(str(raw_path))
    resolved = resolved.expanduser()
    return resolved if str(resolved).strip() else None


async def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        raw = await asyncio.to_thread(path.read_text, encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _extract_openai_key(payload: dict[str, Any]) -> str | None:
    explicit = _normalize_str(payload.get("OPENAI_API_KEY"))
    if explicit:
        return explicit
    return None


def _extract_codex_credentials(payload: dict[str, Any]) -> CodexCredentials | None:
    tokens = payload.get("tokens")
    if not isinstance(tokens, dict):
        return None
    access_token = _normalize_str(tokens.get("access_token"))
    if not access_token:
        return None
    account_id = _normalize_str(tokens.get("account_id"))
    return CodexCredentials(access_token=access_token, account_id=account_id)


async def resolve_openai_api_key(settings: AgenticGatewaySettings) -> str | None:
    """Resolve OpenAI credentials with auth file override."""

    path = _resolve_codex_path(settings)
    if path:
        try:
            is_dir = await asyncio.to_thread(path.is_dir)
        except OSError:
            is_dir = False
        auth_path = path / "auth.json" if is_dir else path
        payload = await _read_json(auth_path)
        if payload:
            key = _extract_openai_key(payload)
            if key:
                return key
    return _normalize_str(os.getenv("OPENAI_API_KEY"))


async def resolve_codex_credentials(
    settings: AgenticGatewaySettings,
) -> CodexCredentials | None:
    """Resolve ChatGPT Codex credentials from ~/.codex/auth.json or env."""

    path = _resolve_codex_path(settings)
    if path:
        try:
            is_dir = await asyncio.to_thread(path.is_dir)
        except OSError:
            is_dir = False
        auth_path = path / "auth.json" if is_dir else path
        payload = await _read_json(auth_path)
        if payload:
            creds = _extract_codex_credentials(payload)
            if creds:
                return creds
    access_token = _normalize_str(
        os.getenv("OPENAI_CODEX_ACCESS_TOKEN") or os.getenv("CODEX_ACCESS_TOKEN")
    )
    if access_token:
        return CodexCredentials(access_token=access_token, account_id=None)
    return None


def resolve_openrouter_api_key(settings: AgenticGatewaySettings) -> str | None:
    """Resolve OpenRouter credentials from settings or env."""

    return _normalize_str(settings.openrouter_local_agent_key) or _normalize_str(
        os.getenv("OPENROUTER_API_KEY")
    )


__all__ = [
    "CodexCredentials",
    "resolve_codex_credentials",
    "resolve_openai_api_key",
    "resolve_openrouter_api_key",
]
