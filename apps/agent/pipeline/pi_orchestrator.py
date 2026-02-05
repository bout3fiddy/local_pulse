"""Run the pi agent orchestrator and load its output payload."""

from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import aiofiles

from apps.agent.auth import (
    resolve_codex_credentials,
    resolve_openai_api_key,
    resolve_openrouter_api_key,
)
from apps.agent.search.overrides import SearchOverrides
from apps.agent.settings import AgenticGatewaySettings, get_agentic_settings
from apps.agent.util import run_artifacts
from apps.agent.util.run_artifacts import (
    append_event,
    ensure_run_dir_async,
    write_artifact,
)
from apps.shared.path_utils import validate_path_component

ALLOWED_POSTER_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
DEFAULT_POSTER_EXT = ".jpg"


class PiAgentError(RuntimeError):
    """Raised when the pi agent runner fails."""


class PiAgentTimeoutError(PiAgentError):
    """Raised when the pi agent runner times out."""


@dataclass(frozen=True)
class PiAgentResult:
    payload: dict[str, Any]
    session_id: str | None


def _resolve_runner_path(settings: AgenticGatewaySettings) -> Path:
    candidate = Path(settings.pi_agent_script)
    if candidate.is_absolute():
        return candidate
    return run_artifacts.repo_root() / candidate


def _guess_extension(filename: str | None, content_type: str | None) -> str:
    if filename:
        suffix = Path(filename).suffix.lower()
        if suffix in ALLOWED_POSTER_EXTS:
            return suffix
    if content_type:
        guessed = mimetypes.guess_extension(content_type) or ""
        if guessed.lower() in ALLOWED_POSTER_EXTS:
            return guessed.lower()
    return DEFAULT_POSTER_EXT


async def _write_binary(path: Path, data: bytes) -> None:
    async with aiofiles.open(path, "wb") as handle:
        await handle.write(data)


async def _write_text(path: Path, data: str) -> None:
    async with aiofiles.open(path, "w", encoding="utf-8") as handle:
        await handle.write(data)


async def _read_json(path: Path) -> dict[str, Any]:
    async with aiofiles.open(path, encoding="utf-8") as handle:
        raw = await handle.read()
    return json.loads(raw)


def _build_user_message(
    *,
    run_id: str,
    image_path: Path,
    metadata: dict[str, Any] | None,
    user_provided_urls: list[str] | None,
    location_hint: str | None,
    venue_place_id: str | None,
    extra_context: str | None,
    ticketing_url: str | None,
    overrides: SearchOverrides | None,
) -> str:
    payload = {
        "run_id": run_id,
        "image_path": str(image_path),
        "page_metadata": metadata or {},
        "pageMetadata": metadata or {},
        "user_provided_urls": user_provided_urls or [],
        "location_hint": location_hint,
        "venue_place_id": venue_place_id,
        "extra_context": extra_context,
        "ticketing_url": ticketing_url,
        "search_overrides": overrides.model_dump() if overrides else None,
    }
    return "Inputs JSON:\n" + json.dumps(payload, indent=2, ensure_ascii=True)


async def _run_runner(
    *,
    command: list[str],
    env: dict[str, str],
    cwd: Path,
    timeout_seconds: float,
) -> tuple[int, str, str]:
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=str(cwd),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise PiAgentError(f"Agent binary not found: {command[0]}") from exc

    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            process.communicate(),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        process.kill()
        await process.communicate()
        raise PiAgentTimeoutError("Pi agent run timed out") from exc

    stdout = stdout_bytes.decode("utf-8", errors="replace")
    stderr = stderr_bytes.decode("utf-8", errors="replace")
    return process.returncode or 0, stdout, stderr


async def _read_session_id(run_dir: Path) -> str | None:
    path = run_dir / "session.json"
    if not path.exists():
        return None
    payload = await _read_json(path)
    session_id = payload.get("session_id")
    return session_id if isinstance(session_id, str) else None


async def run_pi_agent(
    *,
    run_id: str,
    file_bytes: bytes,
    filename: str,
    content_type: str,
    metadata: dict[str, Any] | None,
    user_provided_urls: list[str] | None,
    location_hint: str | None,
    venue_place_id: str | None,
    extra_context: str | None,
    ticketing_url: str | None,
    overrides: SearchOverrides | None,
    output_tool: str | None = None,
    output_file: str | None = None,
    system_prompt_path: str | None = None,
    system_prompt: str | None = None,
    start_event_type: str = "agentic_inputs_started",
    settings: AgenticGatewaySettings | None = None,
) -> PiAgentResult:
    if not validate_path_component(run_id):
        raise PiAgentError("Invalid run_id")

    resolved_settings = settings or get_agentic_settings()
    provider = resolved_settings.pi_provider
    api_key: str | None
    if provider == "openai-codex":
        codex_credentials = await resolve_codex_credentials(resolved_settings)
        if not codex_credentials:
            raise PiAgentError(
                "Codex access token is required for PI_PROVIDER=openai-codex. "
                "Ensure ~/.codex/auth.json contains tokens.access_token or set "
                "OPENAI_CODEX_ACCESS_TOKEN (CODEX_ACCESS_TOKEN)."
            )
        api_key = codex_credentials.access_token
    elif provider == "openai":
        api_key = await resolve_openai_api_key(resolved_settings)
        if not api_key:
            raise PiAgentError(
                "OpenAI API key is required for PI_PROVIDER=openai. "
                "Set OPENAI_API_KEY or provide OPENAI_API_KEY in ~/.codex/auth.json."
            )
    elif provider == "openrouter":
        api_key = resolve_openrouter_api_key(resolved_settings)
        if not api_key:
            raise PiAgentError(
                "OPENROUTER_LOCAL_AGENT_KEY or OPENROUTER_API_KEY "
                "is required for PI_PROVIDER=openrouter."
            )
    else:
        api_key = None

    run_dir = await ensure_run_dir_async(run_id)
    extension = _guess_extension(filename, content_type)
    poster_path = run_dir / f"poster{extension}"
    await _write_binary(poster_path, file_bytes)

    user_message = _build_user_message(
        run_id=run_id,
        image_path=poster_path,
        metadata=metadata,
        user_provided_urls=user_provided_urls,
        location_hint=location_hint,
        venue_place_id=venue_place_id,
        extra_context=extra_context,
        ticketing_url=ticketing_url,
        overrides=overrides,
    )

    user_message_path = run_dir / "user_message.txt"
    await _write_text(user_message_path, user_message)

    env = os.environ.copy()
    env["RUN_ID"] = run_id
    env["USER_MESSAGE_PATH"] = str(user_message_path)
    env["LP_REPO_ROOT"] = str(run_artifacts.repo_root())
    if provider == "openai-codex" and api_key:
        env["OPENAI_CODEX_ACCESS_TOKEN"] = api_key
    elif provider == "openai" and api_key:
        env["OPENAI_API_KEY"] = api_key
    elif provider == "openrouter" and api_key:
        env["OPENROUTER_API_KEY"] = api_key
    env["PI_PROVIDER"] = resolved_settings.pi_provider
    env["PI_MODEL"] = resolved_settings.pi_model
    env["PI_THINKING_LEVEL"] = resolved_settings.pi_thinking_level
    env["PYTHON_BIN"] = sys.executable
    if system_prompt:
        system_prompt_path = run_dir / "system_prompt.txt"
        await _write_text(system_prompt_path, system_prompt)
        env["PI_SYSTEM_PROMPT_PATH"] = str(system_prompt_path)
    elif system_prompt_path:
        env["PI_SYSTEM_PROMPT_PATH"] = system_prompt_path
    if output_tool:
        env["PI_OUTPUT_TOOL"] = output_tool
    if output_file:
        env["PI_OUTPUT_FILE"] = output_file

    runner_path = _resolve_runner_path(resolved_settings)
    command = [resolved_settings.pi_agent_bin, str(runner_path)]

    await append_event(run_dir, {"type": start_event_type})
    return_code, stdout, stderr = await _run_runner(
        command=command,
        env=env,
        cwd=run_artifacts.repo_root(),
        timeout_seconds=resolved_settings.pi_agent_timeout_seconds,
    )

    await _write_text(run_dir / "pi_stdout.txt", stdout)
    await _write_text(run_dir / "pi_stderr.txt", stderr)

    if return_code != 0:
        detail = ""
        if stderr:
            last_line = stderr.strip().splitlines()[-1]
            if last_line:
                detail = f" ({last_line[:180]})"
        raise PiAgentError(f"Pi agent exited with status {return_code}{detail}")

    output_name = output_file or "inputs.json"
    output_path = run_dir / output_name
    if not output_path.exists():
        raise PiAgentError(f"Pi agent did not write {output_name}")

    payload = await _read_json(output_path)
    if not isinstance(payload, dict):
        raise PiAgentError(f"Pi agent {output_name} must be a JSON object")
    artifact_kind = "inputs" if output_name == "inputs.json" else Path(output_name).stem
    await write_artifact(run_dir, output_name, payload, artifact_kind=artifact_kind)

    trace_path = run_dir / "agentic_trace.json"
    if trace_path.exists():
        trace_payload = await _read_json(trace_path)
        await write_artifact(
            run_dir, "agentic_trace.json", trace_payload, artifact_kind="agentic_trace"
        )

    session_id = await _read_session_id(run_dir)
    return PiAgentResult(payload=payload, session_id=session_id)


__all__ = ["PiAgentError", "PiAgentResult", "PiAgentTimeoutError", "run_pi_agent"]
