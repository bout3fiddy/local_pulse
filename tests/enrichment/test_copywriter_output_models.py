"""Tests for CopywriterOutput Pydantic models."""

import pytest
from pydantic import ValidationError

from local_pulse.pipeline.enrichment.copywriter.copywriter_output_models import (
    CopywriterEntity,
    CopywriterEvent,
    CopywriterOutput,
    EmbedUrl,
    EntityUrl,
)


class TestEmbedUrl:
    def test_valid_spotify(self) -> None:
        embed = EmbedUrl(url="https://open.spotify.com/artist/abc", platform="spotify")
        assert embed.platform == "spotify"

    def test_valid_with_context(self) -> None:
        embed = EmbedUrl(
            url="https://open.spotify.com/artist/abc",
            platform="spotify",
            context="headliner",
        )
        assert embed.context == "headliner"

    def test_invalid_platform_rejected(self) -> None:
        with pytest.raises(ValidationError):
            EmbedUrl(url="https://example.com", platform="vimeo")  # type: ignore[arg-type]


class TestEntityUrl:
    def test_valid(self) -> None:
        url = EntityUrl(type="bandcamp", url="https://artist.bandcamp.com")
        assert url.type == "bandcamp"


class TestCopywriterEntity:
    def test_minimal(self) -> None:
        entity = CopywriterEntity(name="DJ Shadow", entity_type="Musician")
        assert entity.name == "DJ Shadow"
        assert entity.description == ""
        assert entity.genre_tags == []
        assert entity.urls == []
        assert entity.embed_urls == []

    def test_full(self) -> None:
        entity = CopywriterEntity(
            name="DJ Shadow",
            entity_type="Musician",
            description="Pioneer of instrumental hip hop.",
            genre_tags=["trip-hop", "instrumental hip hop"],
            origin="Davis, CA",
            urls=[EntityUrl(type="bandcamp", url="https://djshadow.bandcamp.com")],
            embed_urls=[
                EmbedUrl(
                    url="https://open.spotify.com/artist/abc",
                    platform="spotify",
                    context="headliner",
                )
            ],
        )
        assert len(entity.urls) == 1
        assert len(entity.embed_urls) == 1
        assert entity.origin == "Davis, CA"


class TestCopywriterEvent:
    def test_minimal(self) -> None:
        event = CopywriterEvent(title="Night Beats")
        assert event.title == "Night Beats"
        assert event.description == ""
        assert event.description_paragraphs == []
        assert event.genre_tags == []

    def test_full(self) -> None:
        event = CopywriterEvent(
            title="Night Beats",
            description="A night of deep techno.",
            description_paragraphs=["First paragraph.", "Second paragraph."],
            genre_tags=["techno"],
            vibe_tags=["underground"],
            type_tags=["club night"],
            lineup_text="DJ Shadow b2b Cut Chemist",
            embed_urls=[
                EmbedUrl(url="https://open.spotify.com/artist/abc", platform="spotify")
            ],
        )
        assert len(event.description_paragraphs) == 2
        assert event.lineup_text == "DJ Shadow b2b Cut Chemist"


class TestCopywriterOutput:
    def test_minimal(self) -> None:
        output = CopywriterOutput(
            event=CopywriterEvent(title="Test Event"),
        )
        assert output.event.title == "Test Event"
        assert output.entities == []

    def test_full(self) -> None:
        output = CopywriterOutput(
            event=CopywriterEvent(
                title="Night Beats",
                description="Deep techno.",
                genre_tags=["techno"],
            ),
            entities=[
                CopywriterEntity(name="DJ Shadow", entity_type="Musician"),
                CopywriterEntity(name="Paradiso", entity_type="Venue"),
            ],
        )
        assert len(output.entities) == 2

    def test_from_json(self) -> None:
        json_data = {
            "event": {
                "title": "Night Beats",
                "description": "Deep techno.",
                "description_paragraphs": ["More info here."],
                "genre_tags": ["techno"],
                "vibe_tags": ["underground"],
                "type_tags": ["club night"],
                "lineup_text": None,
                "embed_urls": [
                    {"url": "https://open.spotify.com/artist/abc", "platform": "spotify"}
                ],
            },
            "entities": [
                {
                    "name": "DJ Shadow",
                    "entity_type": "Musician",
                    "description": "Pioneer of instrumental hip hop.",
                    "genre_tags": ["trip-hop"],
                    "origin": "Davis, CA",
                    "urls": [{"type": "bandcamp", "url": "https://djshadow.bandcamp.com"}],
                    "embed_urls": [],
                }
            ],
        }
        output = CopywriterOutput.model_validate(json_data)
        assert output.event.title == "Night Beats"
        assert len(output.entities) == 1
        assert output.entities[0].urls[0].type == "bandcamp"

    def test_missing_event_raises(self) -> None:
        with pytest.raises(ValidationError):
            CopywriterOutput.model_validate({"entities": []})

    def test_empty_entities_accepted(self) -> None:
        output = CopywriterOutput.model_validate(
            {"event": {"title": "Solo Event"}}
        )
        assert output.entities == []

    def test_malformed_embed_url_raises(self) -> None:
        with pytest.raises(ValidationError):
            CopywriterOutput.model_validate(
                {
                    "event": {
                        "title": "Test",
                        "embed_urls": [{"url": "http://x.com", "platform": "invalid"}],
                    }
                }
            )
