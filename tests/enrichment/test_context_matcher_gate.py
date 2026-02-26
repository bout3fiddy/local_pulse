"""Tests for context matcher gate parsing and summaries."""

from local_pulse.pipeline.enrichment.services.context_matcher_gate import ContextMatcherGate


class DummyClient:
    async def generate_text_async(self, *_: object, **__: object) -> str:
        return "{\"matches\":[0,2]}"


def test_parse_response_accepts_matches() -> None:
    gate = ContextMatcherGate(DummyClient())
    result = gate._parse_response('{"matches":[0,2]}')
    assert result.matches == [0, 2]


def test_parse_response_filters_invalid() -> None:
    gate = ContextMatcherGate(DummyClient())
    result = gate._parse_response('{"matches":[-1, "a", 1]}')
    assert result.matches == [1]


def test_build_prompt_dedupes_candidates() -> None:
    gate = ContextMatcherGate(DummyClient())
    candidates = [
        {"provider": "spotify", "payload": {"name": "Artist", "url": "u1"}},
        {"provider": "spotify", "payload": {"name": "Artist", "url": "u1"}},
    ]
    prompt, index_map = gate.build_prompt(
        context_document="ctx",
        entity={"name": "Artist", "entity_type": "musical_performer"},
        candidates=candidates,
    )
    assert index_map == []
    assert "\"index\": 0" not in prompt


def test_build_prompt_requires_description_or_genres() -> None:
    gate = ContextMatcherGate(DummyClient())
    candidates = [
        {"provider": "spotify", "payload": {"name": "Artist", "genres": []}},
        {"provider": "soundcloud", "payload": {"username": "Artist", "description": "Bio"}},
    ]
    prompt, index_map = gate.build_prompt(
        context_document="ctx",
        entity={"name": "Artist", "entity_type": "musical_performer"},
        candidates=candidates,
    )
    assert index_map == []
    assert "\"index\": 0" not in prompt


def test_build_prompt_requires_description_location_genres_tracks() -> None:
    gate = ContextMatcherGate(DummyClient())
    candidates = [
        {
            "provider": "soundcloud",
            "payload": {
                "username": "Artist",
                "description": "Bio",
                "city": "Amsterdam",
                "country": "Netherlands",
                "top_tracks": [{"title": "Track 1", "genre": "House"}],
            },
        },
        {
            "provider": "soundcloud",
            "payload": {
                "username": "Artist",
                "description": None,
                "city": None,
                "top_tracks": [],
            },
        },
    ]
    prompt, index_map = gate.build_prompt(
        context_document="ctx",
        entity={"name": "Artist", "entity_type": "musical_performer"},
        candidates=candidates,
    )
    assert index_map == [0]
    assert "\"index\": 0" in prompt


def test_build_prompt_requires_tracks_only() -> None:
    gate = ContextMatcherGate(DummyClient())
    candidates = [
        {"provider": "spotify", "payload": {"name": "Artist", "top_tracks": []}},
        {
            "provider": "spotify",
            "payload": {"name": "Artist", "top_tracks": [{"name": "Track 1"}]},
        },
    ]
    prompt, index_map = gate.build_prompt(
        context_document="ctx",
        entity={"name": "Artist", "entity_type": "musical_performer"},
        candidates=candidates,
    )
    assert index_map == [1]
    assert "\"index\": 0" in prompt
    assert "\"index\": 0" in prompt


def test_summarize_spotify_candidate() -> None:
    gate = ContextMatcherGate(DummyClient())
    candidate = {
        "provider": "spotify",
        "payload": {
            "name": "Artist",
            "genres": ["house"],
            "top_tracks": [{"name": "Track A"}, {"name": "Track B"}],
            "albums": [{"name": "Album A"}],
            "url": "https://open.spotify.com/artist/xyz",
        },
    }
    summary = gate._summarize_candidate(candidate)
    assert summary["name"] == "Artist"
    assert summary["genres"] == ["house"]
    assert summary["top_tracks"] == ["Track A", "Track B"]
    assert summary["top_albums"] == ["Album A"]


def test_summarize_soundcloud_candidate() -> None:
    gate = ContextMatcherGate(DummyClient())
    candidate = {
        "provider": "soundcloud",
        "payload": {
            "username": "User",
            "description": "Bio",
            "city": "Amsterdam",
            "country": "Netherlands",
            "top_tracks": [{"title": "Mix 1", "genre": "House"}],
            "url": "https://soundcloud.com/user",
        },
    }
    summary = gate._summarize_candidate(candidate)
    assert summary["name"] == "User"
    assert summary["location"] == "Amsterdam, Netherlands"
    assert summary["description"] == "Bio"
    assert summary["genres"] == ["House"]
    assert summary["top_tracks"] == ["Mix 1"]
