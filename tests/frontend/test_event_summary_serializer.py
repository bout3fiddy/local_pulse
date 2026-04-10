"""Tests for event summary serializer — dropped-fields regression."""

from local_pulse.public_runtime.serializers.event_summary import build_event_summary
from local_pulse.public_runtime.utils.search_blob import SearchBlobFields


def _fields(**overrides: object) -> SearchBlobFields:
    base: SearchBlobFields = {
        "title": "Test Event",
        "venue_name": "Melkweg",
        "venue_city": "Amsterdam",
        "venue_maps_url": "https://maps.google.com/?cid=123",
        "performers": ["DJ Test"],
        "event_type": "concert",
        "tags": ["electronic", "dance"],
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
    }
    base.update(overrides)  # type: ignore[typeddict-item]
    return base


def test_build_event_summary_maps_tags_from_fields() -> None:
    summary = build_event_summary(
        poster_id="p-1",
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[],
        fields=_fields(tags=["electronic", "dance"]),
        event_datetime=None,
        event_datetimes=None,
        pricing=None,
        is_rejected=False,
        rejection_reason=None,
        rejection_details=None,
    )

    assert summary.tags == ["electronic", "dance"]


def test_build_event_summary_tags_none_when_empty() -> None:
    summary = build_event_summary(
        poster_id="p-2",
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[],
        fields=_fields(tags=[]),
        event_datetime=None,
        event_datetimes=None,
        pricing=None,
        is_rejected=False,
        rejection_reason=None,
        rejection_details=None,
    )

    assert summary.tags is None


def test_build_event_summary_no_location_genre_atmosphere_params() -> None:
    """Verify the dropped params are not accepted by the function signature."""
    import inspect

    sig = inspect.signature(build_event_summary)
    param_names = set(sig.parameters.keys())
    for dropped in ("location", "genres", "overall_theme", "atmosphere"):
        assert dropped not in param_names, f"Dropped param '{dropped}' still in signature"


def test_build_event_summary_no_dropped_fields_on_model() -> None:
    """Verify EventSummary instances do not carry the removed fields."""
    summary = build_event_summary(
        poster_id="p-3",
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[],
        fields=_fields(),
        event_datetime=None,
        event_datetimes=None,
        pricing=None,
        is_rejected=False,
        rejection_reason=None,
        rejection_details=None,
    )

    model_fields = set(summary.model_fields.keys())
    for dropped in ("location", "genres", "overall_theme", "atmosphere", "atmosphere_tags"):
        assert dropped not in model_fields, f"Dropped field '{dropped}' still on EventSummary"


def test_build_event_summary_venue_fields() -> None:
    summary = build_event_summary(
        poster_id="p-4",
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[],
        fields=_fields(venue_name="Paradiso", venue_city="Amsterdam"),
        event_datetime=None,
        event_datetimes=None,
        pricing=None,
        is_rejected=False,
        rejection_reason=None,
        rejection_details=None,
    )

    assert summary.venue_name == "Paradiso"
    assert summary.venue_city == "Amsterdam"
