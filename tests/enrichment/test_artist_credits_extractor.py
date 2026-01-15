"""Tests for artist credits extraction from Pulse Script."""

from apps.pipeline.compiler.artist_credits_extractor import (
    extract_artist_credits_from_pulse_script,
)


def test_extract_artist_credits_parses_artwork_section() -> None:
    script = (
        "# Title\n\n"
        "## Artwork\n"
        "- **Artwork:** Lara Bruggeman, [Sam Example](https://example.com)\n"
        "- **Design:** Alice & Bob\n"
        "## Lineup\n"
        "- DJ Test\n"
    )

    credits = extract_artist_credits_from_pulse_script(script)
    assert [(c.name, c.slug, c.role) for c in credits] == [
        ("Lara Bruggeman", "lara-bruggeman", "Artwork"),
        ("Sam Example", "sam-example", "Artwork"),
        ("Alice", "alice", "Design"),
        ("Bob", "bob", "Design"),
    ]


def test_extract_artist_credits_defaults_role_when_missing() -> None:
    script = "## Credits\n- Lara Bruggeman\n"

    credits = extract_artist_credits_from_pulse_script(script)
    assert len(credits) == 1
    assert credits[0].name == "Lara Bruggeman"
    assert credits[0].slug == "lara-bruggeman"
    assert credits[0].role == "Artwork"


def test_extract_artist_credits_returns_empty_when_no_section() -> None:
    script = "# Title\nEvent\n"

    credits = extract_artist_credits_from_pulse_script(script)
    assert credits is None
