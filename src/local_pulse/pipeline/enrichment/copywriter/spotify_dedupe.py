"""Utilities for de-duplicating Spotify URLs in compiled Pulse Script output."""

import re
from collections.abc import Callable
from dataclasses import dataclass

SPOTIFY_CANONICAL_PATTERN = re.compile(
    r"https?://(?:open\.)?spotify\.com/(?:embed/)?(artist|track|album|playlist)/([a-zA-Z0-9]+)",
    re.IGNORECASE,
)
HEADLINER_SECTION_PATTERN = re.compile(r"=== HEADLINER ===(.*?)(?=\n===|\Z)", re.DOTALL)
SPOTIFY_URL_PATTERN = re.compile(r"Spotify URL:\s*(\S+)", re.IGNORECASE)
ENTITY_SEPARATOR = "## Entity:"
LineProcessor = Callable[[str], str | None]


@dataclass(frozen=True)
class SpotifyDedupeResult:
    """Result contract for Spotify dedupe processing."""

    pulse_script: str
    duplicate_count: int


class SpotifyEmbedManager:
    """Owns Spotify headliner URL extraction and section-level dedupe flow."""

    def extract_headliner_spotify_url(self, context_doc: str) -> str | None:
        """Extract headliner Spotify URL from context document."""
        if not context_doc:
            return None

        match = HEADLINER_SECTION_PATTERN.search(context_doc)
        if not match:
            return None
        section = match.group(1)
        url_match = SPOTIFY_URL_PATTERN.search(section or "")
        if not url_match:
            return None
        return url_match.group(1).strip()

    def dedupe_headliner_spotify(
        self,
        pulse_script: str,
        headliner_url: str | None,
    ) -> SpotifyDedupeResult:
        """Deduplicate Spotify URLs while preserving canonical headliner placement."""
        if not pulse_script or not headliner_url:
            return SpotifyDedupeResult(pulse_script=pulse_script, duplicate_count=0)

        variants = collect_spotify_variants(headliner_url)
        occurrence_count = sum(pulse_script.count(url) for url in variants)
        duplicate_count = max(0, occurrence_count - 1)

        if ENTITY_SEPARATOR not in pulse_script:
            main_content = insert_headliner_url(pulse_script, headliner_url)
            main_content = strip_non_headliner_spotify(main_content, variants)
            deduped = dedupe_url_lines(main_content, variants, keep_first=True)
            return SpotifyDedupeResult(pulse_script=deduped, duplicate_count=duplicate_count)

        main_content, entity_block = pulse_script.split(ENTITY_SEPARATOR, 1)
        if not any(url in main_content for url in variants):
            main_content = insert_headliner_url(main_content, headliner_url)

        main_content = strip_non_headliner_spotify(main_content, variants)
        main_deduped = dedupe_url_lines(main_content, variants, keep_first=True)
        entity_deduped = dedupe_url_lines(
            f"{ENTITY_SEPARATOR}{entity_block}",
            variants,
            keep_first=False,
        )
        return SpotifyDedupeResult(
            pulse_script=main_deduped + entity_deduped,
            duplicate_count=duplicate_count,
        )


def _process_lines(content: str, *, processor: LineProcessor) -> str:
    trailing_newline = "\n" if content.endswith("\n") else ""
    processed: list[str] = []
    for line in content.splitlines():
        maybe_line = processor(line)
        if maybe_line is not None:
            processed.append(maybe_line)
    return "\n".join(processed) + trailing_newline


def _line_contains_target_url(line: str, target_urls: set[str]) -> bool:
    return any(url in line for url in target_urls)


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

    seen = False

    def process_line(line: str) -> str | None:
        nonlocal seen
        if _line_contains_target_url(line, target_urls):
            if keep_first and not seen:
                seen = True
                return line
            return None
        return line

    return _process_lines(content, processor=process_line)


def strip_non_headliner_spotify(content: str, headliner_variants: set[str]) -> str:
    """Remove Spotify URL lines that are not the headliner URL."""
    if not content:
        return content

    if not SPOTIFY_CANONICAL_PATTERN.search(content):
        return content

    def process_line(line: str) -> str | None:
        if SPOTIFY_CANONICAL_PATTERN.search(line):
            return line if _line_contains_target_url(line, headliner_variants) else None
        return line

    return _process_lines(content, processor=process_line)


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
