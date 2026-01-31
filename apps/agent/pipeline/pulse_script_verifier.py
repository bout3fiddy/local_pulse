from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from apps.agent.util.jsonio import json_dumps
from apps.integrations.openrouter.client import OpenRouterClient

logger = logging.getLogger(__name__)

PROMPT_PATH = (
    Path(__file__).resolve().parents[1] / "prompts" / "pulse_script_verifier_instructions.txt"
)
VERIFIER_TEMPERATURE = 0.0
VERIFIER_MAX_TOKENS = 800
ALLOWED_SEVERITIES = {"low", "medium", "high"}


@dataclass(frozen=True)
class VerifierIssue:
    type: str
    severity: str
    location: str | None
    summary: str
    detail: str
    suggested_fix: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "severity": self.severity,
            "location": self.location,
            "summary": self.summary,
            "detail": self.detail,
            "suggested_fix": self.suggested_fix,
        }


@dataclass(frozen=True)
class VerifierResult:
    approved: bool
    issues: list[VerifierIssue]
    notes: list[str]

    @property
    def has_blockers(self) -> bool:
        return any(issue.severity in {"medium", "high"} for issue in self.issues)


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _build_input(
    *,
    compiled_script: str,
    vision_entities: list[dict[str, Any]],
    enriched_entities: list[dict[str, Any]],
    evidence_sources: list[dict[str, Any]],
    location_hint: str | None,
    ticketing_url: str | None,
    schema_version: str,
) -> dict[str, Any]:
    return {
        "compiled_script": compiled_script,
        "vision_entities": vision_entities,
        "enriched_entities": enriched_entities,
        "evidence_sources": evidence_sources,
        "location_hint": location_hint,
        "ticketing_url": ticketing_url,
        "schema_version": schema_version,
    }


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
        elif char == "}":
            depth -= 1
            if depth == 0 and start is not None:
                return text[start : idx + 1]
    return None


def _parse_json_block(raw: str) -> dict[str, Any] | None:
    raw = raw.strip()
    if not raw:
        return None
    try:
        payload = json.loads(raw)
        if isinstance(payload, dict):
            return payload
    except json.JSONDecodeError:
        pass
    match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.DOTALL)
    if match:
        try:
            payload = json.loads(match.group(1))
            if isinstance(payload, dict):
                return payload
        except json.JSONDecodeError:
            pass
    blob = _extract_first_json_object(raw)
    if blob:
        try:
            payload = json.loads(blob)
            if isinstance(payload, dict):
                return payload
        except json.JSONDecodeError:
            return None
    return None


def _normalize_severity(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if raw in ALLOWED_SEVERITIES:
        return raw
    return "medium"


def _coerce_issue(raw: Any) -> VerifierIssue | None:
    if not isinstance(raw, dict):
        return None
    issue_type = str(raw.get("type") or "unknown")
    severity = _normalize_severity(raw.get("severity"))
    summary = str(raw.get("summary") or "").strip()
    detail = str(raw.get("detail") or "").strip()
    location = raw.get("location")
    if location is not None:
        location = str(location)
    suggested_fix = raw.get("suggested_fix")
    if suggested_fix is not None:
        suggested_fix = str(suggested_fix)
    return VerifierIssue(
        type=issue_type,
        severity=severity,
        location=location,
        summary=summary,
        detail=detail,
        suggested_fix=suggested_fix,
    )


def parse_verifier_response(response_text: str) -> VerifierResult:
    payload = _parse_json_block(response_text)
    if payload is None:
        return VerifierResult(
            approved=False,
            issues=[
                VerifierIssue(
                    type="invalid_response",
                    severity="high",
                    location=None,
                    summary="Verifier returned invalid JSON",
                    detail="Failed to parse verifier response as JSON object.",
                    suggested_fix="Re-run verifier with strict JSON output.",
                )
            ],
            notes=[],
        )

    approved = bool(payload.get("approved"))
    issues_raw = payload.get("issues") or []
    issues: list[VerifierIssue] = []
    if isinstance(issues_raw, list):
        for item in issues_raw:
            issue = _coerce_issue(item)
            if issue:
                issues.append(issue)

    notes_raw = payload.get("notes") or []
    notes: list[str] = []
    if isinstance(notes_raw, list):
        notes = [str(item) for item in notes_raw if str(item).strip()]

    return VerifierResult(approved=approved, issues=issues, notes=notes)


def build_verifier_guidance(result: VerifierResult) -> str:
    if not result.issues:
        return ""
    lines = ["Verifier issues to fix:"]
    for issue in result.issues:
        summary = issue.summary or issue.type
        lines.append(f"- [{issue.severity}] {issue.type}: {summary}")
    return "\n".join(lines)


async def verify_pulse_script(
    *,
    compiled_script: str,
    vision_entities: list[dict[str, Any]],
    enriched_entities: list[dict[str, Any]],
    evidence_sources: list[dict[str, Any]],
    location_hint: str | None,
    ticketing_url: str | None,
    schema_version: str,
    run_id: str | None,
    client: OpenRouterClient,
) -> VerifierResult:
    prompt = _load_prompt()
    payload = _build_input(
        compiled_script=compiled_script,
        vision_entities=vision_entities,
        enriched_entities=enriched_entities,
        evidence_sources=evidence_sources,
        location_hint=location_hint,
        ticketing_url=ticketing_url,
        schema_version=schema_version,
    )
    query = f"{prompt}\n\nInput JSON:\n{json_dumps(payload, indent=2)}"
    response_text = await client.generate_text_async(
        query=query,
        max_tokens=VERIFIER_MAX_TOKENS,
        temperature=VERIFIER_TEMPERATURE,
        poster_id=None,
        run_id=run_id,
        stage="verify",
    )
    return parse_verifier_response(response_text)


__all__ = [
    "VerifierIssue",
    "VerifierResult",
    "build_verifier_guidance",
    "parse_verifier_response",
    "verify_pulse_script",
]
