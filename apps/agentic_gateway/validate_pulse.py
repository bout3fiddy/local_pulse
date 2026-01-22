from __future__ import annotations

from typing import Any

from apps.pipeline.compiler.search_blob_extractor import (
    SearchBlobExtractionError,
    extract_search_blob,
)
from apps.shared.html_sanitizer import sanitize_pulse_script


def validate_pulse_script(
    pulse_script: str, *, region: str | None = None
) -> tuple[bool, list[str], str, dict[str, Any] | None]:
    """Sanitize + validate a pulse script by ensuring search_blob extraction succeeds.

    @return: (valid, errors, sanitized_script, search_blob)
    """
    errors: list[str] = []
    sanitized = sanitize_pulse_script(pulse_script)

    try:
        blob = extract_search_blob(sanitized, region=region or "unknown")
        return True, errors, sanitized, blob
    except SearchBlobExtractionError as e:
        errors.append(str(e))
        return False, errors, sanitized, None
    except Exception as e:  # pragma: no cover
        errors.append(f"Unexpected validation error: {type(e).__name__}: {e}")
        return False, errors, sanitized, None
