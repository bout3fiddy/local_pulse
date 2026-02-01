"""Agent vision tool (OpenRouter/OpenAI/Codex multimodal call)."""

from __future__ import annotations

import ast
import asyncio
import base64
import io
import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from apps.agent.auth import (
    resolve_codex_credentials,
    resolve_openai_api_key,
    resolve_openrouter_api_key,
)
from apps.agent.prompts.vision_json_schema import (
    VISION_JSON_SCHEMA,
    VISION_JSON_SCHEMA_NAME,
)
from apps.agent.prompts.vision_prompt import build_vision_prompt
from apps.agent.prompts.vision_prompt_template import VISION_SCHEMA_VERSION
from apps.agent.settings import AgenticGatewaySettings, get_agentic_settings
from apps.shared.url_validator import URLValidationError, async_safe_fetch, validate_url_safe

logger = logging.getLogger(__name__)

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"
OPENAI_CODEX_RESPONSES_URL = "https://chatgpt.com/backend-api/codex/responses"
CODEX_JWT_CLAIM_PATH = "https://api.openai.com/auth"
CODEX_JWT_PARTS = 3
SCHEMA_FALLBACK_TOKENS = (
    "response_format",
    "json_schema",
    "structured outputs",
    "schema must be object or boolean",
)
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_IMAGE_SIZE_BYTES = 20 * 1024 * 1024
DEFAULT_RESIZE_MAX_DIMENSION = 2048
DEFAULT_JPEG_QUALITY = 85
FALLBACK_JPEG_QUALITY = 60
SYSTEM_MESSAGE = (
    "Return only valid JSON that matches the schema. Do not include markdown or commentary."
)


def _normalize_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def _should_fallback_schema(error_text: str) -> bool:
    return any(token in error_text for token in SCHEMA_FALLBACK_TOKENS)


def _openai_system_role(model: str) -> str:
    lowered = model.lower()
    if lowered.startswith(("gpt-5", "o1", "o3")):
        return "developer"
    return "system"


def _extract_error_text(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text
    message = payload.get("error", {}).get("message") if isinstance(payload, dict) else None
    if isinstance(message, str) and message:
        return message
    return response.text


def _image_not_supported(error_text: str) -> bool:
    lowered = error_text.lower()
    return "image" in lowered and any(
        phrase in lowered
        for phrase in ("not supported", "unsupported", "does not support", "no endpoints")
    )


def _extract_openai_output_text(payload: dict[str, Any]) -> str:
    output_text = payload.get("output_text")
    if isinstance(output_text, str):
        return output_text

    output = payload.get("output")
    parts: list[str] = []
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "message":
                content = item.get("content")
                if isinstance(content, list):
                    for part in content:
                        if not isinstance(part, dict):
                            continue
                        part_type = part.get("type")
                        text: str | None
                        if part_type in {"output_text", "text"}:
                            text = part.get("text")
                        elif part_type == "refusal":
                            text = part.get("refusal")
                        else:
                            text = None
                        if isinstance(text, str):
                            parts.append(text)
            elif item.get("type") in {"output_text", "text"}:
                text = item.get("text") or item.get("output_text")
                if isinstance(text, str):
                    parts.append(text)
    if parts:
        return "".join(parts)
    raise VisionToolError("Unexpected OpenAI response format")


def _decode_jwt_payload(token: str) -> dict[str, Any] | None:
    try:
        parts = token.split(".")
        if len(parts) != CODEX_JWT_PARTS:
            return None
        payload_b64 = parts[1]
        padding = "=" * (-len(payload_b64) % 4)
        decoded = base64.urlsafe_b64decode(payload_b64 + padding)
        payload = json.loads(decoded.decode("utf-8"))
    except (ValueError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _extract_codex_account_id(token: str, fallback: str | None) -> str | None:
    payload = _decode_jwt_payload(token)
    if payload:
        claim = payload.get(CODEX_JWT_CLAIM_PATH)
        if isinstance(claim, dict):
            account_id = _normalize_str(claim.get("chatgpt_account_id"))
            if account_id:
                return account_id
    return fallback


async def _iter_sse_events(response: httpx.Response) -> list[dict[str, Any]]:
    buffer = ""
    events: list[dict[str, Any]] = []
    async for chunk in response.aiter_text():
        buffer += chunk.replace("\r\n", "\n")
        while "\n\n" in buffer:
            chunk_data, buffer = buffer.split("\n\n", 1)
            data_lines = [
                line[5:].strip() for line in chunk_data.split("\n") if line.startswith("data:")
            ]
            if not data_lines:
                continue
            data = "\n".join(data_lines).strip()
            if not data or data == "[DONE]":
                continue
            try:
                event = json.loads(data)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict):
                events.append(event)
    return events


class VisionToolError(RuntimeError):
    """Raised when vision tool execution fails."""


@dataclass(frozen=True)
class VisionToolResult:
    success: bool
    vision_result: dict[str, Any] | None = None
    processing_time: float = 0.0
    error: str | None = None


def _ensure_rgb(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", image.size, (255, 255, 255))
        if image.mode == "P":
            image = image.convert("RGBA")
        background.paste(image, mask=image.split()[-1] if image.mode == "RGBA" else None)
        return background
    if image.mode != "RGB":
        return image.convert("RGB")
    return image


def _resize_if_needed(image: Image.Image) -> Image.Image:
    width, height = image.size
    max_dim = max(width, height)
    if max_dim <= DEFAULT_RESIZE_MAX_DIMENSION:
        return image
    ratio = DEFAULT_RESIZE_MAX_DIMENSION / max_dim
    new_size = (int(width * ratio), int(height * ratio))
    logger.info("Resizing image from %sx%s to %sx%s", width, height, new_size[0], new_size[1])
    return image.resize(new_size, Image.Resampling.LANCZOS)


def _encode_image_to_base64(image: Image.Image) -> str:
    rgb_image = _ensure_rgb(image)
    resized = _resize_if_needed(rgb_image)
    buffer = io.BytesIO()
    resized.save(buffer, format="JPEG", quality=DEFAULT_JPEG_QUALITY, optimize=True)
    image_bytes = buffer.getvalue()

    if len(image_bytes) > DEFAULT_MAX_IMAGE_SIZE_BYTES:
        logger.warning(
            "Image size %s exceeds limit %s, re-encoding",
            len(image_bytes),
            DEFAULT_MAX_IMAGE_SIZE_BYTES,
        )
        buffer = io.BytesIO()
        resized.save(buffer, format="JPEG", quality=FALLBACK_JPEG_QUALITY, optimize=True)
        image_bytes = buffer.getvalue()

    if len(image_bytes) > DEFAULT_MAX_IMAGE_SIZE_BYTES:
        raise VisionToolError(f"Image too large even after compression: {len(image_bytes)} bytes")

    return base64.b64encode(image_bytes).decode("utf-8")


async def _load_image(image_path: str) -> Image.Image:
    if image_path.startswith("http://") or image_path.startswith("https://"):
        try:
            response = await async_safe_fetch(
                image_path,
                timeout=DEFAULT_TIMEOUT_SECONDS,
                validator=lambda url: validate_url_safe(url, allow_local_urls=False),
            )
        except URLValidationError as exc:
            raise VisionToolError(f"Image URL blocked: {exc}") from exc
        if len(response.content) > DEFAULT_MAX_IMAGE_SIZE_BYTES:
            raise VisionToolError("Remote image exceeds size limit")
        return Image.open(io.BytesIO(response.content))

    path = Path(image_path)
    exists = await asyncio.to_thread(path.exists)
    if not exists:
        raise VisionToolError(f"Image file not found: {image_path}")
    content = await asyncio.to_thread(path.read_bytes)
    return Image.open(io.BytesIO(content))


async def _call_openrouter(
    *,
    api_key: str,
    model: str,
    prompt: str,
    base64_image: str,
    max_tokens: int | None,
    temperature: float,
    timeout_seconds: float,
) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_MESSAGE},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"},
                    },
                ],
            },
        ],
        "temperature": temperature,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": VISION_JSON_SCHEMA_NAME,
                "strict": True,
                "schema": VISION_JSON_SCHEMA,
            },
        },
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
            response_text = response.text
            if _image_not_supported(response_text):
                raise VisionToolError(
                    f"PI_MODEL does not support image input: {model}. "
                    "Choose a multimodal model for PI_MODEL."
                )
            should_fallback = _should_fallback_schema(response_text)
            if should_fallback:
                payload["response_format"] = {"type": "json_object"}
                response = await client.post(OPENROUTER_CHAT_URL, json=payload, headers=headers)
            if response.is_error and should_fallback:
                payload.pop("response_format", None)
                response = await client.post(OPENROUTER_CHAT_URL, json=payload, headers=headers)
            if response.is_error:
                raise VisionToolError(
                    f"OpenRouter error {response.status_code}: {response.text[:200]}"
                )
        data = response.json()

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise VisionToolError("Unexpected OpenRouter response format") from exc

    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    if isinstance(content, str):
        return content
    raise VisionToolError("Unexpected OpenRouter content type")


async def _call_openai(
    *,
    api_key: str,
    model: str,
    prompt: str,
    base64_image: str,
    max_tokens: int | None,
    temperature: float,
    timeout_seconds: float,
) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "input": [
            {
                "role": _openai_system_role(model),
                "content": [{"type": "input_text", "text": SYSTEM_MESSAGE}],
            },
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {
                        "type": "input_image",
                        "image_url": f"data:image/jpeg;base64,{base64_image}",
                    },
                ],
            },
        ],
        "temperature": temperature,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": VISION_JSON_SCHEMA_NAME,
                "strict": True,
                "schema": VISION_JSON_SCHEMA,
            },
        },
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
            if _image_not_supported(response_text):
                raise VisionToolError(
                    f"PI_MODEL does not support image input: {model}. "
                    "Choose a multimodal model for PI_MODEL."
                )
            should_fallback = _should_fallback_schema(response_text)
            if should_fallback:
                payload["response_format"] = {"type": "json_object"}
                response = await client.post(OPENAI_RESPONSES_URL, json=payload, headers=headers)
            if response.is_error and should_fallback:
                response_text = _extract_error_text(response)
                payload.pop("response_format", None)
                response = await client.post(OPENAI_RESPONSES_URL, json=payload, headers=headers)
            if response.is_error:
                response_text = _extract_error_text(response)
                raise VisionToolError(f"OpenAI error {response.status_code}: {response_text[:200]}")
        data = response.json()

    return _extract_openai_output_text(data)


async def _call_openai_codex(
    *,
    api_key: str,
    account_id: str | None,
    model: str,
    prompt: str,
    base64_image: str,
    max_tokens: int | None,
    temperature: float,
    timeout_seconds: float,
) -> str:
    resolved_account_id = _extract_codex_account_id(api_key, account_id)
    if not resolved_account_id:
        raise VisionToolError("Failed to resolve Codex account id from token.")

    payload: dict[str, Any] = {
        "model": model,
        "store": False,
        "stream": True,
        "instructions": SYSTEM_MESSAGE,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {
                        "type": "input_image",
                        "image_url": f"data:image/jpeg;base64,{base64_image}",
                    },
                ],
            },
        ],
        "text": {"verbosity": "medium"},
        "include": ["reasoning.encrypted_content"],
        "tool_choice": "auto",
        "parallel_tool_calls": True,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": VISION_JSON_SCHEMA_NAME,
                "strict": True,
                "schema": VISION_JSON_SCHEMA,
            },
        },
    }
    if max_tokens is not None:
        payload["max_output_tokens"] = max_tokens
    if temperature is not None:
        payload["temperature"] = temperature

    headers = {
        "Authorization": f"Bearer {api_key}",
        "chatgpt-account-id": resolved_account_id,
        "OpenAI-Beta": "responses=experimental",
        "originator": "local-pulse",
        "User-Agent": "local-pulse-agent",
        "accept": "text/event-stream",
        "content-type": "application/json",
    }

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        response_formats = [
            payload.get("response_format"),
            {"type": "json_object"},
            None,
        ]
        for response_format in response_formats:
            if response_format is None:
                payload.pop("response_format", None)
            else:
                payload["response_format"] = response_format

            async with client.stream(
                "POST", OPENAI_CODEX_RESPONSES_URL, json=payload, headers=headers
            ) as response:
                if response.is_error:
                    await response.aread()
                    response_text = _extract_error_text(response)
                    if _image_not_supported(response_text):
                        raise VisionToolError(
                            f"PI_MODEL does not support image input: {model}. "
                            "Choose a multimodal model for PI_MODEL."
                        )
                    if response_format is not None and _should_fallback_schema(response_text):
                        continue
                    raise VisionToolError(
                        f"OpenAI Codex error {response.status_code}: {response_text[:200]}"
                    )

                events = await _iter_sse_events(response)

            response_payload: dict[str, Any] | None = None
            for event in events:
                event_type = event.get("type")
                if event_type == "error":
                    raise VisionToolError(
                        f"OpenAI Codex error: {event.get('message', 'unknown error')}"
                    )
                if event_type == "response.failed":
                    error_message = None
                    response_error = event.get("response", {}).get("error")
                    if isinstance(response_error, dict):
                        error_message = response_error.get("message")
                    raise VisionToolError(error_message or "Codex response failed")
                if event_type in {"response.done", "response.completed"}:
                    response_payload = event.get("response")
                    break

            if response_payload:
                return _extract_openai_output_text(response_payload)

    raise VisionToolError("Codex response did not include output text")


def _parse_vision_response(response_text: str) -> dict[str, Any]:
    raw = response_text.strip()
    direct = _safe_json_loads(raw) if raw else None
    if isinstance(direct, dict):
        direct.setdefault("schema_version", VISION_SCHEMA_VERSION)
        return direct

    match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", response_text, re.DOTALL)
    json_str = match.group(1) if match else _extract_first_json_object(response_text)
    if not json_str:
        logger.error("Vision response did not contain JSON. Excerpt: %s", raw[:500])
        raise VisionToolError("No JSON found in vision response")

    result = _safe_json_loads(json_str)
    if result is None:
        raise VisionToolError("Invalid JSON in vision response")

    if isinstance(result, dict):
        result.setdefault("schema_version", VISION_SCHEMA_VERSION)
    return result


def _extract_first_json_object(text: str) -> str | None:
    start = None
    depth = 0
    in_string = False
    escape = False

    for idx, char in enumerate(text):
        if start is None:
            if char == "{":
                start = idx
                depth = 1
            continue

        if in_string:
            if escape:
                escape = False
                continue
            if char == "\\":
                escape = True
                continue
            if char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
            continue
        if char == "{":
            depth += 1
            continue
        if char == "}":
            depth -= 1
            if depth == 0:
                return text[start : idx + 1]

    return None


def _safe_json_loads(text: str) -> Any | None:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        try:
            repaired = ast.literal_eval(text)
        except (SyntaxError, ValueError):
            return None
        if isinstance(repaired, (dict, list, str, int, float, bool)) or repaired is None:
            return repaired
        return None


async def run_vision_analysis(
    *,
    image_path: str,
    context_doc: str,
    location_hint: str | None = None,
    extra_context: str | None = None,
    existing_event_types: list[str] | None = None,
    max_tokens: int | None = None,
    poster_id: str | None = None,
    run_id: str | None = None,
    stage: str | None = None,
    settings: AgenticGatewaySettings | None = None,
) -> VisionToolResult:
    resolved_settings = settings or get_agentic_settings()
    provider = resolved_settings.pi_provider
    codex_account_id: str | None = None
    if provider == "openai-codex":
        codex_credentials = await resolve_codex_credentials(resolved_settings)
        if not codex_credentials:
            return VisionToolResult(
                success=False,
                error=(
                    "Codex access token is required for PI_PROVIDER=openai-codex. "
                    "Ensure ~/.codex/auth.json contains tokens.access_token or set "
                    "OPENAI_CODEX_ACCESS_TOKEN (CODEX_ACCESS_TOKEN)."
                ),
            )
        api_key = codex_credentials.access_token
        codex_account_id = codex_credentials.account_id
    elif provider == "openai":
        api_key = await resolve_openai_api_key(resolved_settings)
        if not api_key:
            return VisionToolResult(
                success=False,
                error=(
                    "OpenAI API key is required for PI_PROVIDER=openai. "
                    "Set OPENAI_API_KEY or provide OPENAI_API_KEY in ~/.codex/auth.json."
                ),
            )
    elif provider == "openrouter":
        api_key = resolve_openrouter_api_key(resolved_settings)
        if not api_key:
            return VisionToolResult(
                success=False,
                error=(
                    "OPENROUTER_LOCAL_AGENT_KEY or OPENROUTER_API_KEY "
                    "is required for PI_PROVIDER=openrouter."
                ),
            )
    else:
        return VisionToolResult(
            success=False,
            error=f"Unsupported PI_PROVIDER for vision: {provider}",
        )

    prompt = build_vision_prompt(
        context_doc=context_doc,
        location_hint=location_hint or "",
        extra_context=extra_context or "",
        existing_event_types=existing_event_types or [],
    )

    vision_start = time.time()
    try:
        image = await _load_image(image_path)
        base64_image = await asyncio.to_thread(_encode_image_to_base64, image)

        async def _call_provider(requested_max_tokens: int | None) -> str:
            if provider == "openai-codex":
                return await _call_openai_codex(
                    api_key=api_key,
                    account_id=codex_account_id,
                    model=resolved_settings.pi_model,
                    prompt=prompt,
                    base64_image=base64_image,
                    max_tokens=requested_max_tokens,
                    temperature=0.1,
                    timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
                )
            if provider == "openai":
                return await _call_openai(
                    api_key=api_key,
                    model=resolved_settings.pi_model,
                    prompt=prompt,
                    base64_image=base64_image,
                    max_tokens=requested_max_tokens,
                    temperature=0.1,
                    timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
                )
            return await _call_openrouter(
                api_key=api_key,
                model=resolved_settings.pi_model,
                prompt=prompt,
                base64_image=base64_image,
                max_tokens=requested_max_tokens,
                temperature=0.1,
                timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
            )

        response_text = await _call_provider(max_tokens)
        try:
            parsed = _parse_vision_response(response_text)
        except VisionToolError:
            if max_tokens is None:
                raise
            logger.warning(
                "Vision response parse failed with max_tokens=%s; retrying without max_tokens.",
                max_tokens,
            )
            response_text = await _call_provider(None)
            parsed = _parse_vision_response(response_text)

        processing_time = time.time() - vision_start
        return VisionToolResult(
            success=True,
            vision_result=parsed if isinstance(parsed, dict) else None,
            processing_time=processing_time,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "Vision tool failed (poster_id=%s, run_id=%s, stage=%s): %s",
            poster_id,
            run_id,
            stage,
            exc,
            exc_info=True,
        )
        return VisionToolResult(
            success=False,
            processing_time=time.time() - vision_start,
            error=str(exc),
        )


__all__ = ["VisionToolError", "VisionToolResult", "run_vision_analysis"]
