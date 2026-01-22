from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from apps.agentic_gateway.errors import ExternalToolError

URL_RE = re.compile(r"https?://[^\s)\]]+", re.IGNORECASE)
INSTAGRAM_HANDLE_RE = re.compile(r"(?:@)([A-Za-z0-9_.]{2,30})")


def _extract_urls(text: str) -> list[str]:
    urls = URL_RE.findall(text or "")
    # de-dup while preserving order
    seen: set[str] = set()
    out: list[str] = []
    for u in urls:
        uu = u.rstrip(".,;:)]}\"'\n\r\t")
        if uu.lower() in seen:
            continue
        seen.add(uu.lower())
        out.append(uu)
    return out


def _extract_instagram_handles(text: str) -> list[str]:
    handles = INSTAGRAM_HANDLE_RE.findall(text or "")
    seen: set[str] = set()
    out: list[str] = []
    for h in handles:
        hh = h.strip().lstrip("@").lower()
        if not hh or hh in seen:
            continue
        seen.add(hh)
        out.append(hh)
    return out


def _get_moondream_client(endpoint: str):
    """Return a moondream client bound to an endpoint.

    We target Moondream Station's local endpoint (default http://localhost:2020/v1).
    """
    try:
        import moondream as md  # type: ignore
    except Exception as e:  # pragma: no cover
        raise ExternalToolError(
            "moondream python package not installed. Install it (and run Moondream Station) to use moondream-extract."
        ) from e

    try:
        return md.vl(endpoint=endpoint)
    except Exception as e:  # pragma: no cover
        raise ExternalToolError(
            f"Failed to init moondream client for endpoint={endpoint}: {e}"
        ) from e


def _query(model, image, prompt: str) -> str:
    try:
        result = model.query(image, prompt)
    except Exception as e:  # pragma: no cover
        raise ExternalToolError(f"Moondream query failed: {e}") from e

    # moondream returns dict-like response objects in some versions, string in others.
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        # common response shape: {"answer": "..."}
        if "answer" in result and isinstance(result["answer"], str):
            return result["answer"]
        if "text" in result and isinstance(result["text"], str):
            return result["text"]
    return str(result)


def moondream_extract(
    *,
    image_path: str,
    endpoint: str = "http://localhost:2020/v1",
) -> dict[str, Any]:
    """Run a small, deterministic set of Moondream queries against an image.

    Intended for:
      - OCR-ish poster text extraction
      - pulling obvious hints (title, venue, date/time, URLs)

    This is *not* the final structured extraction. The orchestrator (Opus) should treat
    this output as "vision notes" and then normalize into the pipeline's schemas.
    """

    image_path = str(Path(image_path))
    if not Path(image_path).exists():
        raise ExternalToolError(f"Image not found: {image_path}")

    model = _get_moondream_client(endpoint)

    try:
        from PIL import Image

        image = Image.open(image_path)
    except Exception as e:  # pragma: no cover
        raise ExternalToolError(f"Failed to open image for moondream: {e}") from e

    questions: list[tuple[str, str]] = [
        (
            "poster_text",
            "Transcribe all text you can read from this event poster. Preserve line breaks. Include URLs and @handles.",
        ),
        ("title", "What is the event title/name?"),
        (
            "date_time",
            "What is the event date and start/end times? If multiple, list them clearly.",
        ),
        ("venue", "What is the venue name and city?"),
        ("lineup", "List the artists/DJs/performers shown on the poster."),
        ("price_age", "What is the price and age restriction (if any)?"),
        ("urls", "List all URLs shown on the poster."),
        ("handles", "List all social media handles shown (especially Instagram)."),
    ]

    answers: dict[str, str] = {}
    for key, prompt in questions:
        answers[key] = _query(model, image, prompt).strip()

    ocr_text = answers.get("poster_text", "")
    urls = _extract_urls("\n".join([ocr_text, answers.get("urls", "")]))
    handles = _extract_instagram_handles("\n".join([ocr_text, answers.get("handles", "")]))

    return {
        "endpoint": endpoint,
        "image_path": image_path,
        "answers": answers,
        "ocr_text": ocr_text,
        "urls": urls,
        "instagram_handles": handles,
    }
