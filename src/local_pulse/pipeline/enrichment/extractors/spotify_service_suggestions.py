"""Spotify venue suggestion helper payload builder."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.extractors.spotify_result_parser import SpotifyResultParser


@dataclass(frozen=True)
class SpotifyVenueSuggestions:
    """Provide external venue API suggestions for artists."""

    parser: SpotifyResultParser

    def build(self, artist_name: str, location: str | None) -> dict[str, Any]:
        return {
            "artist_name": artist_name,
            "location": location,
            "venue_data": [],
            "integration_suggestions": {
                "apis_to_consider": [
                    {
                        "name": "Songkick API",
                        "description": "Concert and venue information",
                        "url": "https://www.songkick.com/developer",
                    },
                    {
                        "name": "Bandsintown API",
                        "description": "Artist events and venue data",
                        "url": "https://app.bandsintown.com/api/overview",
                    },
                    {
                        "name": "Ticketmaster Discovery API",
                        "description": "Events and venue information",
                        "url": "https://developer.ticketmaster.com/products-and-docs/apis/discovery-api/v2/",
                    },
                    {
                        "name": "Last.fm API",
                        "description": "Artist events and venue data",
                        "url": "https://www.last.fm/api",
                    },
                ],
                "integration_approach": [
                    "1. Use Spotify to get comprehensive artist information",
                    "2. Cross-reference artist data with venue APIs using artist name/ID",
                    "3. Combine Spotify metadata with venue/concert information",
                    "4. Enrich with location data from Google Places API",
                ],
            },
            "metadata": {
                "timestamp": self.parser.get_current_timestamp(),
                "note": "Spotify API does not provide venue information directly",
            },
        }
