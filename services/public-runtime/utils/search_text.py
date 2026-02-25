"""Search text normalization and tokenization helpers.

These utilities are intentionally language-agnostic:
- Normalize with unicode NFKD + strip combining marks (best-effort diacritic folding).
- Lowercase.
- Split on non-alphanumeric characters (unicode-aware).
"""

from __future__ import annotations

import unicodedata


def normalize_search_text(value: str) -> str:
    """
    Normalize a search phrase into a stable, language-agnostic form.

    Notes:
    - Uses unicode-aware `str.isalnum()` to avoid ASCII-only behavior.
    - Diacritics are removed best-effort (e.g., "Beyoncé" -> "beyonce").
    """
    if not value:
        return ""

    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower()

    cleaned: list[str] = []
    for ch in value:
        cleaned.append(ch if ch.isalnum() else " ")
    return " ".join("".join(cleaned).split())


def tokenize_search_text(value: str) -> list[str]:
    """Tokenize into alphanumeric runs (unicode-aware) without changing character casing."""
    if not value:
        return []

    tokens: list[str] = []
    current: list[str] = []
    for ch in value:
        if ch.isalnum():
            current.append(ch)
            continue
        if current:
            tokens.append("".join(current))
            current = []

    if current:
        tokens.append("".join(current))

    return tokens


__all__ = ["normalize_search_text", "tokenize_search_text"]
