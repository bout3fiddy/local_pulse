"""Utilities for de-duplicating Spotify URLs in compiled Pulse Script output."""

import re

SPOTIFY_CANONICAL_PATTERN = re.compile(
    r"https?://(?:open\.)?spotify\.com/(?:embed/)?(artist|track|album|playlist)/([a-zA-Z0-9]+)",
    re.IGNORECASE,
)


def collect_spotify_variants(url: str) -> set[str]:
    """Collect canonical and embed URL variants for a Spotify URL."""
    variants = {url}
    match = SPOTIFY_CANONICAL_PATTERN.search(url)
    if not match:
        return variants

    kind, identifier = match.groups()
    variants.add(f"https://open.spotify.com/{kind}/{identifier}")
    variants.add(f"https://open.spotify.com/embed/{kind}/{identifier}")
    return variants


def dedupe_url_lines(content: str, target_urls: set[str], *, keep_first: bool) -> str:
    """Remove duplicate lines containing any target URL variants."""
    if not content or not target_urls:
        return content

    if not any(url in content for url in target_urls):
        return content

    lines = content.splitlines()
    deduped: list[str] = []
    seen = False
    for line in lines:
        if any(url in line for url in target_urls):
            if keep_first and not seen:
                deduped.append(line)
                seen = True
            elif not keep_first:
                continue
            else:
                continue
        else:
            deduped.append(line)

    trailing_newline = "\n" if content.endswith("\n") else ""
    return "\n".join(deduped) + trailing_newline


def strip_non_headliner_spotify(content: str, headliner_variants: set[str]) -> str:
    """Remove Spotify URL lines that are not the headliner URL."""
    if not content:
        return content

    if not SPOTIFY_CANONICAL_PATTERN.search(content):
        return content

    cleaned_lines: list[str] = []
    for line in content.splitlines():
        if SPOTIFY_CANONICAL_PATTERN.search(line):
            if any(url in line for url in headliner_variants):
                cleaned_lines.append(line)
            else:
                continue
        else:
            cleaned_lines.append(line)

    trailing_newline = "\n" if content.endswith("\n") else ""
    return "\n".join(cleaned_lines) + trailing_newline


def insert_headliner_url(main_content: str, headliner_url: str) -> str:
    """Insert headliner URL before the first section heading if missing."""
    if not main_content or headliner_url in main_content:
        return main_content

    lines = main_content.splitlines()
    insert_idx = None
    for idx, line in enumerate(lines):
        if line.strip().startswith("## "):
            insert_idx = idx
            break

    if insert_idx is None:
        insert_idx = len(lines)

    if insert_idx > 0 and lines[insert_idx - 1].strip():
        lines.insert(insert_idx, "")
        insert_idx += 1

    lines.insert(insert_idx, headliner_url)

    if insert_idx + 1 < len(lines) and lines[insert_idx + 1].strip():
        lines.insert(insert_idx + 1, "")

    return "\n".join(lines)
