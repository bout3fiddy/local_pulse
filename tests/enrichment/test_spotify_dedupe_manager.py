"""Tests for spotify dedupe manager primitives."""

from local_pulse.pipeline.enrichment.copywriter.spotify_dedupe import SpotifyEmbedManager


class TestSpotifyEmbedManager:
    def test_extract_headliner_spotify_url(self) -> None:
        manager = SpotifyEmbedManager()
        context_doc = """
=== HEADLINER ===
Name: Artist
Spotify URL: https://open.spotify.com/artist/abc123
"""

        result = manager.extract_headliner_spotify_url(context_doc)

        assert result == "https://open.spotify.com/artist/abc123"

    def test_extract_headliner_spotify_url_returns_none_when_missing(self) -> None:
        manager = SpotifyEmbedManager()

        result = manager.extract_headliner_spotify_url("No headliner section here")

        assert result is None

    def test_dedupe_headliner_spotify_counts_duplicates(self) -> None:
        manager = SpotifyEmbedManager()
        headliner_url = "https://open.spotify.com/artist/abc123"
        pulse_script = (
            "# Event Title\n\n"
            f"{headliner_url}\n"
            f"{headliner_url}\n"
        )

        result = manager.dedupe_headliner_spotify(
            pulse_script=pulse_script,
            headliner_url=headliner_url,
        )

        assert result.pulse_script.count(headliner_url) == 1
        assert result.duplicate_count == 1
        assert result.pulse_script.endswith("\n")

    def test_dedupe_headliner_spotify_inserts_to_main_when_only_in_entities(self) -> None:
        manager = SpotifyEmbedManager()
        headliner_url = "https://open.spotify.com/artist/abc123"
        pulse_script = (
            "# Event Title\n\n"
            "## Entity: Artist\n\n"
            f"{headliner_url}\n"
            f"{headliner_url}\n"
        )

        result = manager.dedupe_headliner_spotify(
            pulse_script=pulse_script,
            headliner_url=headliner_url,
        )

        assert result.pulse_script.count(headliner_url) == 1
        assert result.pulse_script.split("## Entity:")[0].count(headliner_url) == 1
        assert result.duplicate_count == 1

    def test_dedupe_headliner_spotify_keeps_original_when_no_headliner(self) -> None:
        manager = SpotifyEmbedManager()
        pulse_script = "# Event Title\n\nNo spotify links"

        result = manager.dedupe_headliner_spotify(pulse_script=pulse_script, headliner_url=None)

        assert result.pulse_script == pulse_script
        assert result.duplicate_count == 0
