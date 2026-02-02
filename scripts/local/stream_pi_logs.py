#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import textwrap
from dataclasses import dataclass, field
from pathlib import Path


ANSI_RESET = "\033[0m"
ANSI_DIM = "\033[2m"
ANSI_BOLD = "\033[1m"
ANSI_RED = "\033[31m"
ANSI_GREEN = "\033[32m"
ANSI_YELLOW = "\033[33m"
ANSI_BLUE = "\033[34m"
ANSI_MAGENTA = "\033[35m"
ANSI_CYAN = "\033[36m"


def _use_color() -> bool:
    return sys.stdout.isatty() and os.getenv("NO_COLOR") is None


def _c(code: str, text: str) -> str:
    if not USE_COLOR:
        return text
    return f"{code}{text}{ANSI_RESET}"


def _wrap(text: str, width: int = 120, prefix: str | None = None) -> str:
    if prefix:
        indent = f"{prefix} "
        return "\n".join(
            textwrap.fill(
                line,
                width=width,
                initial_indent=indent,
                subsequent_indent=indent,
            )
            for line in text.splitlines()
            if line
        )
    return "\n".join(textwrap.fill(line, width=width) for line in text.splitlines() if line)


def _format_header(run_id: str) -> str:
    header = f"Run {run_id}"
    return _c(ANSI_BOLD + ANSI_CYAN, f"\n{header}\n" + ("─" * len(header)))


def _format_status(line: str) -> str:
    return _c(ANSI_GREEN, line)


def _format_tool(line: str, error: bool = False) -> str:
    color = ANSI_RED if error else ANSI_BLUE
    return _c(color, line)


def _format_thinking(line: str) -> str:
    return _c(ANSI_MAGENTA, line)


def _format_meta(line: str) -> str:
    return _c(ANSI_DIM, line)


def _format_prefix(run_id: str, event: dict[str, object]) -> str:
    timestamp = event.get("timestamp")
    if not isinstance(timestamp, str) or not timestamp:
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return _c(ANSI_DIM, f"[{timestamp}] [{run_id}]")


def _extract_tool_name(payload: dict[str, object]) -> str | None:
    if "toolName" in payload and isinstance(payload["toolName"], str):
        return payload["toolName"]
    tool_call = payload.get("toolCall")
    if isinstance(tool_call, dict) and isinstance(tool_call.get("name"), str):
        return tool_call["name"]
    return None


def _extract_thinking_delta(payload: dict[str, object]) -> str | None:
    msg_event = payload.get("assistantMessageEvent")
    if not isinstance(msg_event, dict):
        return None
    if msg_event.get("type") != "text_delta":
        return None
    content_index = msg_event.get("contentIndex")
    if not isinstance(content_index, int):
        return None
    partial = msg_event.get("partial")
    if not isinstance(partial, dict):
        return None
    content = partial.get("content")
    if not isinstance(content, list) or content_index >= len(content):
        return None
    item = content[content_index]
    if not isinstance(item, dict):
        return None
    if item.get("type") != "thinking":
        return None
    delta = msg_event.get("delta")
    return delta if isinstance(delta, str) else None


def _format_event(run_id: str, event: dict[str, object]) -> list[str]:
    output: list[str] = []
    event_type = event.get("type")

    if event_type == "agent_log_line":
        line = event.get("line")
        if isinstance(line, str):
            output.append(_format_status(line))
        return output

    if event_type == "tool_started":
        payload = event.get("payload")
        if isinstance(payload, dict):
            tool_name = _extract_tool_name(payload) or "tool"
            output.append(_format_tool(f"[tool] {tool_name} started"))
        return output

    if event_type == "tool_finished":
        payload = event.get("payload")
        if isinstance(payload, dict):
            tool_name = _extract_tool_name(payload) or "tool"
            is_error = bool(payload.get("isError"))
            line = f"[tool] {tool_name} {'failed' if is_error else 'finished'}"
            if is_error:
                result = payload.get("result")
                if isinstance(result, dict):
                    content = result.get("content")
                    if isinstance(content, list) and content:
                        first = content[0]
                        if isinstance(first, dict) and isinstance(first.get("text"), str):
                            line = f"{line}: {first['text']}"
            output.append(_format_tool(line, error=is_error))
        return output

    if event_type == "llm_message":
        payload = event.get("payload")
        if isinstance(payload, dict):
            delta = _extract_thinking_delta(payload)
            if delta:
                output.append(_format_thinking(f"[think] {delta}"))
        return output

    if event_type == "run_finished":
        output.append(_format_meta("[run] finished"))
        return output

    return output


@dataclass
class RunFileState:
    path: Path
    position: int = 0


@dataclass
class RunState:
    run_id: str
    run_dir: Path
    pi_events: RunFileState | None = None
    run_events: RunFileState | None = None
    printed_header: bool = False


def _format_run_event(run_dir: Path, event: dict[str, object]) -> list[str]:
    output: list[str] = []
    event_type = event.get("type")
    payload = event.get("payload")

    def _payload_str(key: str) -> str | None:
        if not isinstance(payload, dict):
            return None
        value = payload.get(key)
        return value if isinstance(value, str) else None

    if event_type == "agentic_inputs_started":
        output.append(_format_meta("[inputs] agentic inputs started"))
    elif event_type == "agentic_inputs_ready":
        output.append(_format_meta("[inputs] agentic inputs ready"))
    elif event_type == "agentic_inputs_failed":
        output.append(_format_tool("[inputs] agentic inputs failed", error=True))
    elif event_type == "agentic_inputs_compiled":
        output.append(_format_meta("[inputs] agentic inputs compiled"))
    elif event_type == "upload_started":
        output.append(_format_meta("[upload] started"))
    elif event_type == "upload_completed":
        if isinstance(payload, dict):
            poster_id = payload.get("poster_id")
            accepted = payload.get("accepted")
            duplicate = payload.get("duplicate")
            parts = []
            if poster_id:
                parts.append(f"poster_id={poster_id}")
            if accepted is not None:
                parts.append(f"accepted={accepted}")
            if duplicate is not None:
                parts.append(f"duplicate={duplicate}")
            suffix = f" ({', '.join(parts)})" if parts else ""
            output.append(_format_meta(f"[upload] completed{suffix}"))
        else:
            output.append(_format_meta("[upload] completed"))
    elif event_type == "upload_validation_failed":
        output.append(_format_tool("[upload] validation failed", error=True))
    elif event_type == "upload_quota_exceeded":
        message = _payload_str("error")
        output.append(
            _format_tool(
                f"[upload] quota exceeded{f': {message}' if message else ''}", error=True
            )
        )
    elif event_type == "upload_failed":
        message = _payload_str("error")
        output.append(
            _format_tool(f"[upload] failed{f': {message}' if message else ''}", error=True)
        )
    elif event_type == "draft_linked":
        draft_id = _payload_str("draft_id")
        suffix = f" ({draft_id})" if draft_id else ""
        output.append(_format_meta(f"[draft] linked{suffix}"))
    elif event_type == "run_completed":
        output.append(_format_meta("[run] completed"))
    elif event_type == "input_url_validation_failed":
        if isinstance(payload, dict):
            invalid_urls = payload.get("invalid_urls") or []
            if isinstance(invalid_urls, list):
                output.append(
                    _format_tool(
                        f"[inputs] invalid URLs: {len(invalid_urls)}", error=True
                    )
                )
    elif event_type == "search_metrics":
        if isinstance(payload, dict):
            op = payload.get("operation")
            units = payload.get("units")
            cost = payload.get("estimated_cost_units")
            line = f"[search] {op}" if op else "[search]"
            if units is not None:
                line += f" units={units}"
            if cost is not None:
                line += f" cost_units={cost}"
            output.append(_format_meta(line))
    elif event_type == "artifact_written":
        if isinstance(payload, dict):
            name = payload.get("name")
            if isinstance(name, str):
                output.append(_format_meta(f"[artifact] {name}"))
                artifact_lines = _summarize_artifact(run_dir, name)
                output.extend(_format_meta(line) for line in artifact_lines)

    return output


def _summarize_artifact(run_dir: Path, filename: str) -> list[str]:
    summary: list[str] = []
    path = run_dir / filename
    if not path.exists() or path.suffix != ".json":
        return summary
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return summary

    if filename == "inputs.json" and isinstance(payload, dict):
        ticketing = payload.get("ticketing_url")
        location = payload.get("location_hint")
        venue_place_id = payload.get("venue_place_id")
        user_urls = payload.get("user_provided_urls") or []
        if isinstance(user_urls, list) and user_urls:
            summary.append(f"  urls: {len(user_urls)}")
        if ticketing:
            summary.append(f"  ticketing_url: {ticketing}")
        if location:
            summary.append(f"  location_hint: {location}")
        if venue_place_id:
            summary.append(f"  venue_place_id: {venue_place_id}")
        return summary

    if filename == "agentic_trace.json" and isinstance(payload, dict):
        selected = payload.get("selected")
        if isinstance(selected, dict):
            event = selected.get("event") or {}
            ticketing = selected.get("ticketing") or {}
            entities = selected.get("entities") or []
            if isinstance(event, dict) and event.get("url"):
                summary.append(f"  event: {event['url']}")
            if isinstance(ticketing, dict) and ticketing.get("url"):
                summary.append(f"  ticketing: {ticketing['url']}")
            if isinstance(entities, list) and entities:
                entity_urls = [
                    entry.get("url")
                    for entry in entities
                    if isinstance(entry, dict) and entry.get("url")
                ]
                if entity_urls:
                    summary.append(f"  entities: {', '.join(entity_urls[:3])}")
        return summary

    if filename == "upload_response.json" and isinstance(payload, dict):
        poster_id = payload.get("poster_id")
        accepted = payload.get("accepted")
        duplicate = payload.get("duplicate")
        if poster_id:
            summary.append(f"  poster_id: {poster_id}")
        if accepted is not None:
            summary.append(f"  accepted: {accepted}")
        if duplicate is not None:
            summary.append(f"  duplicate: {duplicate}")
        return summary

    return summary


def _should_include_run(pi_events: Path, start_time: float, include_existing: bool) -> bool:
    if include_existing:
        return True
    try:
        return pi_events.stat().st_mtime >= start_time
    except OSError:
        return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", default=".agentic_runs", help="Run artifacts root directory")
    parser.add_argument("--poll-interval", type=float, default=1.0, help="Polling interval seconds")
    parser.add_argument(
        "--include-existing",
        action="store_true",
        help="Also stream runs that existed before the streamer started",
    )
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    states: dict[str, RunState] = {}
    start_time = time.time()

    while True:
        if run_dir.exists():
            for run_path in run_dir.iterdir():
                if not run_path.is_dir():
                    continue
                pi_events = run_path / "pi_events.jsonl"
                run_events = run_path / "events.jsonl"
                if not pi_events.exists():
                    continue
                run_id = run_path.name
                if run_id not in states:
                    if not _should_include_run(pi_events, start_time, args.include_existing):
                        continue
                    states[run_id] = RunState(
                        run_id=run_id,
                        run_dir=run_path,
                        pi_events=RunFileState(path=pi_events),
                        run_events=RunFileState(path=run_events) if run_events.exists() else None,
                    )
                else:
                    state = states[run_id]
                    if state.run_events is None and run_events.exists():
                        state.run_events = RunFileState(path=run_events)

        for run_id, state in list(states.items()):
            if state.pi_events and state.pi_events.path.exists():
                _stream_file(state, state.pi_events, lambda evt: _format_event(run_id, evt))
            if state.run_events and state.run_events.path.exists():
                _stream_file(
                    state,
                    state.run_events,
                    lambda evt: _format_run_event(state.run_dir, evt),
                )

        sys.stdout.flush()
        time.sleep(args.poll_interval)


USE_COLOR = _use_color()


def _stream_file(
    run_state: RunState,
    file_state: RunFileState,
    formatter,
) -> None:
    try:
        with file_state.path.open("r", encoding="utf-8") as handle:
            handle.seek(file_state.position)
            for raw_line in handle:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not run_state.printed_header:
                    print(_format_header(run_state.run_id))
                    run_state.printed_header = True
                prefix = _format_prefix(run_state.run_id, event)
                for formatted in formatter(event):
                    if formatted:
                        print(_wrap(formatted, prefix=prefix))
            file_state.position = handle.tell()
    except Exception:
        return


if __name__ == "__main__":
    main()
