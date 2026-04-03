"""Shared text normalization utilities."""

QUOTE_CHARS: frozenset[str] = frozenset({"'", '"'})
QUOTED_VALUE_MIN_LENGTH = 2


def strip_wrapping_quotes(value: str) -> str:
    """Remove balanced wrapping single/double quotes and surrounding whitespace.

    Returns the stripped inner content, or an empty string when nothing
    meaningful remains after stripping.
    """
    normalized = value.strip()
    if (
        len(normalized) >= QUOTED_VALUE_MIN_LENGTH
        and normalized[0] == normalized[-1]
        and normalized[0] in QUOTE_CHARS
    ):
        normalized = normalized[1:-1].strip()
    return normalized


def normalize_email(email: str) -> str | None:
    """Lowercase and strip an email address.

    Returns ``None`` when the result is empty.
    """
    normalized = email.lower().strip()
    return normalized or None
