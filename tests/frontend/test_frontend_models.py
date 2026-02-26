from __future__ import annotations

from local_pulse.public_runtime.models import Entity, Event, EventSummary, FrontendBaseModel


def test_frontend_models_inherit_shared_base_model() -> None:
    assert issubclass(Entity, FrontendBaseModel)
    assert issubclass(Event, FrontendBaseModel)
    assert issubclass(EventSummary, FrontendBaseModel)


def test_frontend_models_ignore_unknown_fields() -> None:
    summary = EventSummary(
        poster_id="poster-1",
        title="Demo Event",
        poster_url="https://example.com/poster.jpg",
        unknown_field="ignored",
    )

    payload = summary.model_dump()
    assert payload["poster_id"] == "poster-1"
    assert "unknown_field" not in payload
