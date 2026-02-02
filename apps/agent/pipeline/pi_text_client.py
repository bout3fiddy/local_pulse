"""PI-provider backed text generation client for agentic pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from apps.agent.auth import (
    resolve_codex_credentials,
    resolve_openai_api_key,
    resolve_openrouter_api_key,
)
from apps.agent.pipeline.vision_tool import (
    DEFAULT_TIMEOUT_SECONDS,
    OPENAI_CODEX_RESPONSES_URL,
    OPENAI_RESPONSES_URL,
    OPENROUTER_CHAT_URL,
    _extract_codex_account_id,
    _extract_error_text,
    _extract_openai_output_text,
    _iter_sse_events,
)
from apps.agent.settings import AgenticGatewaySettings, get_agentic_settings
from apps.shared.llm_client import TextGenerationClient


class PiTextClientError(RuntimeError):
    """Raised when PI text generation fails."""


@dataclass
class PiTextClient(TextGenerationClient):
    """Text generation client that uses the configured PI provider."""

    settings: AgenticGatewaySettings

    def __init__(self, settings: AgenticGatewaySettings | None = None) -> None:
        self.settings = settings or get_agentic_settings()

    async def generate_text_async(
        self,
        query: str,
        max_tokens: int | None = None,
        temperature: float = 0.0,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> str:
        _ = poster_id
        _ = run_id
        _ = stage

        if not query or not query.strip():
            return ""

        provider = self.settings.pi_provider
        model = self.settings.pi_model

        if provider == "openai-codex":
            codex_credentials = await resolve_codex_credentials(self.settings)
            if not codex_credentials:
                raise PiTextClientError(
                    "Codex access token is required for PI_PROVIDER=openai-codex. "
                    "Ensure ~/.codex/auth.json contains tokens.access_token or set "
                    "OPENAI_CODEX_ACCESS_TOKEN (CODEX_ACCESS_TOKEN)."
                )
            return await _call_openai_codex_text(
                api_key=codex_credentials.access_token,
                account_id=codex_credentials.account_id,
                model=model,
                prompt=query,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
            )

        if provider == "openai":
            api_key = await resolve_openai_api_key(self.settings)
            if not api_key:
                raise PiTextClientError(
                    "OpenAI API key is required for PI_PROVIDER=openai. "
                    "Set OPENAI_API_KEY or provide it via ~/.codex/auth.json."
                )
            return await _call_openai_text(
                api_key=api_key,
                model=model,
                prompt=query,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
            )

        if provider == "openrouter":
            api_key = resolve_openrouter_api_key(self.settings)
            if not api_key:
                raise PiTextClientError(
                    "OPENROUTER_LOCAL_AGENT_KEY or OPENROUTER_API_KEY is required "
                    "for PI_PROVIDER=openrouter."
                )
            return await _call_openrouter_text(
                api_key=api_key,
                model=model,
                prompt=query,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
            )

        raise PiTextClientError(f"Unsupported PI_PROVIDER for text: {provider}")


async def _call_openrouter_text(
    *,
    api_key: str,
    model: str,
    prompt: str,
    max_tokens: int | None,
    temperature: float,
    timeout_seconds: float,
) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        response = await client.post(OPENROUTER_CHAT_URL, json=payload, headers=headers)
        if response.is_error:
            raise PiTextClientError(
                f"OpenRouter error {response.status_code}: {response.text[:200]}"
            )
        data = response.json()

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise PiTextClientError("Unexpected OpenRouter response format") from exc

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    if isinstance(content, str):
        return content
    raise PiTextClientError("Unexpected OpenRouter content type")


async def _call_openai_text(
    *,
    api_key: str,
    model: str,
    prompt: str,
    max_tokens: int | None,
    temperature: float,
    timeout_seconds: float,
) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "input": [
            {
                "role": "user",
                "content": [{"type": "input_text", "text": prompt}],
            }
        ],
        "temperature": temperature,
    }
    if max_tokens is not None:
        payload["max_output_tokens"] = max_tokens

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        response = await client.post(OPENAI_RESPONSES_URL, json=payload, headers=headers)
        if response.is_error:
            response_text = _extract_error_text(response)
            raise PiTextClientError(f"OpenAI error {response.status_code}: {response_text[:200]}")
        data = response.json()

    return _extract_openai_output_text(data)


async def _call_openai_codex_text(
    *,
    api_key: str,
    account_id: str | None,
    model: str,
    prompt: str,
    max_tokens: int | None,
    temperature: float,
    timeout_seconds: float,
) -> str:
    _ = max_tokens
    _ = temperature
    resolved_account_id = _extract_codex_account_id(api_key, account_id)
    if not resolved_account_id:
        raise PiTextClientError("Failed to resolve Codex account id from token.")

    payload: dict[str, Any] = {
        "model": model,
        "store": False,
        "stream": True,
        "instructions": "",
        "input": [
            {
                "role": "user",
                "content": [{"type": "input_text", "text": prompt}],
            }
        ],
        "text": {"verbosity": "medium"},
        "include": ["reasoning.encrypted_content"],
        "tool_choice": "auto",
        "parallel_tool_calls": True,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "chatgpt-account-id": resolved_account_id,
        "OpenAI-Beta": "responses=experimental",
        "originator": "local-pulse",
        "User-Agent": "local-pulse-agent",
        "accept": "text/event-stream",
        "content-type": "application/json",
    }

    async with (
        httpx.AsyncClient(timeout=timeout_seconds) as client,
        client.stream(
            "POST", OPENAI_CODEX_RESPONSES_URL, json=payload, headers=headers
        ) as response,
    ):
        if response.is_error:
            await response.aread()
            response_text = _extract_error_text(response)
            raise PiTextClientError(
                f"OpenAI Codex error {response.status_code}: {response_text[:200]}"
            )

        events = await _iter_sse_events(response)

    response_payload: dict[str, Any] | None = None
    for event in events:
        event_type = event.get("type")
        if event_type == "error":
            raise PiTextClientError(f"OpenAI Codex error: {event.get('message', 'unknown')}")
        if event_type == "response.failed":
            error_message = None
            response_error = event.get("response", {}).get("error")
            if isinstance(response_error, dict):
                error_message = response_error.get("message")
            raise PiTextClientError(error_message or "Codex response failed")
        if event_type in {"response.done", "response.completed"}:
            response_payload = event.get("response")
            break

    if response_payload:
        return _extract_openai_output_text(response_payload)

    raise PiTextClientError("Codex response did not include output text")


__all__ = ["PiTextClient", "PiTextClientError"]
