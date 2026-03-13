"""Pure directives payload for the public read-only MCP surface."""

from functools import lru_cache
from hashlib import sha256
from typing import Any

from local_pulse.mcp.prompts.system import build_system_prompt
from local_pulse.mcp.tools.schemas import RESEARCH_PAYLOAD_SCHEMA_VERSION

INGEST_DIRECTIVES_VERSION = "2026-02-19.1"
INGEST_DIRECTIVES_UPDATED_AT = "2026-02-19T00:00:00Z"
INGEST_DIRECTIVES_FIRST_CALL = "lp.ingest.get_directives"


def _build_cli_ingest_template() -> dict[str, Any]:
    return {
        "file": "./poster.jpg",
        "url": ["https://example.com/event"],
        "city": "Venue Name, City, Country",
        "ticket_url": "https://tickets.example.com/event",
        "title": "Event Title",
        "datetime": "2026-04-04T14:00:00+02:00",
        "venue": "Venue Name",
        "venue_city": "Amsterdam",
        "context": "Optional caller context",
    }


@lru_cache(maxsize=1)
def cached_ingest_directives_payload() -> dict[str, Any]:
    """Return the cached directives payload exposed by public read surfaces."""

    system_prompt = build_system_prompt()
    system_prompt_hash = sha256(system_prompt.encode("utf-8")).hexdigest()
    prompt_bundle = {
        "system": {
            "id": "system.base",
            "hash": system_prompt_hash,
            "text": system_prompt,
        },
    }

    # Build expected prompt receipts from the bundle
    prompt_receipts_expected: list[dict[str, str]] = []
    if system_prompt_hash.strip():
        prompt_receipts_expected.append(
            {
                "prompt_key": "system",
                "prompt_hash": system_prompt_hash.strip().lower(),
            }
        )

    checksum_source = "\n\n".join(
        (
            INGEST_DIRECTIVES_VERSION,
            RESEARCH_PAYLOAD_SCHEMA_VERSION,
            system_prompt,
        )
    )
    checksum = sha256(checksum_source.encode("utf-8")).hexdigest()
    return {
        "directives_version": INGEST_DIRECTIVES_VERSION,
        "updated_at": INGEST_DIRECTIVES_UPDATED_AT,
        "checksum_sha256": checksum,
        "research_payload_schema_version": RESEARCH_PAYLOAD_SCHEMA_VERSION,
        "required_first_call": INGEST_DIRECTIVES_FIRST_CALL,
        "submission": {
            "mode": "cli",
            "command": "lp ingest <file> [--url <url>...] [--city <hint>] [--ticket-url <url>]",
            "status_command": "lp status <run_id>",
            "note": (
                "MCP is read-only. The `lp` CLI uses `/api/cli/*` for reads and "
                "`/api/v1/*` for authenticated submission."
            ),
        },
        "required_artifacts": [
            "event poster or video file",
            "reliable event/ticketing/venue URLs",
            "enough context to resolve date, time, venue, and ticketing",
        ],
        "media_selection_rules": [
            "Explore event + adjacent organizer/ticketing/venue URLs before selecting media.",
            "Use event-relevant poster/photo assets from source URLs; do not use webpage screenshots.",
            "Favor media that makes the event title, date/time, and venue legible.",
        ],
        "quality_gates": {
            "fatal_blockers": [
                "missing_vision_events",
                "screenshot_media_disallowed",
                "invalid_vision_result_schema",
                "insufficient_vision_evidence",
                "missing_event_source",
                "invalid_research_payload",
                "unsafe_source_url",
            ],
            "warnings": [
                "vision_source_not_event_related",
            ],
        },
        "guidance": {
            "use_web_research": True,
            "single_event_only": True,
            "quality_bar": [
                "use reliable event/ticketing/venue sources",
                "avoid hallucinated fields and unsafe URLs",
                "produce complete date/time/venue/ticketing coverage",
                "do not use webpage screenshots",
            ],
        },
        "prompt_bundle": prompt_bundle,
        "prompt_receipts_expected": prompt_receipts_expected,
        "apply_request_template": _build_cli_ingest_template(),
        "prompt_receipts_required": False,
    }
