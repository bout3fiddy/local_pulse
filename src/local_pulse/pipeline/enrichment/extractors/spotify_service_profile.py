"""Spotify profile scoring helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.extractors.spotify_result_parser import SpotifyResultParser


@dataclass(frozen=True)
class SpotifyProfileScorer:
    """Evaluate whether a Spotify profile is meaningful."""

    parser: SpotifyResultParser

    def is_valid(self, spotify_data: dict[str, Any] | None) -> bool:
        return self.parser.is_profile_valid(spotify_data)
