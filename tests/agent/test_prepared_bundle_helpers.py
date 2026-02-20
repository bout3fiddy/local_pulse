import httpx
import pytest
from pathlib import Path

from apps.agent.pipeline import prepared_bundle
from apps.agent.pipeline.prepared_bundle import (
    PREPARED_BUNDLE_SCHEMA_VERSION,
    _canonical_events_for_apply,
    _event_type_for_apply,
    _extract_vision_override,
    _download_to_temp,
    _extract_script_urls,
    _provider_names,
    _resolve_primary_image_source,
    _validate_media_items,
    _vision_has_extractable_event_data,
    _validated_staged_media_path,
    apply_prepared_bundle,
)
from apps.pipeline.enrichment.protocols import EnrichmentProviderRegistry
from apps.shared.settings import settings

VALID_PULSE_SCRIPT = """# Jazz Night at TivoliVredenburg

- **Date:** Wednesday, January 15, 2026
- **Time:** 20:00
- **Price:** €15-25
- **Venue:** [TivoliVredenburg](@venue), Vredenburgkade 11, 3511 WC Utrecht
- **Genre:** Jazz, Fusion
- **Vibe:** Intimate, Sophisticated
- **Ticketing:** https://tickets.tivolivredenburg.nl/event/123

Featuring:
[Chet Baker Tribute Band](@artist) and [Amsterdam Jazz Quartet](@artist)

An evening of smooth jazz in the heart of Utrecht.
"""


class DummyProvider:
    def __init__(self, name: str) -> None:
        self._name = name

    @property
    def provider_name(self) -> str:
        return self._name

    def can_enrich(self, entity_type: str) -> bool:
        return True

    async def enrich(self, entity: dict[str, str], **_: object) -> None:  # pragma: no cover - unused
        return None

    def get_extractor(self) -> None:  # pragma: no cover - unused
        return None


def test_provider_names_handles_registry() -> None:
    registry = EnrichmentProviderRegistry()
    registry.register(DummyProvider("spotify"))
    registry.register(DummyProvider("soundcloud"))

    assert _provider_names(registry) == ["soundcloud", "spotify"]
    assert _provider_names(None) == []


def test_extract_vision_override_from_pre_input_outputs() -> None:
    payload = {
        "vision_result": {
            "success": True,
            "vision_result": {"poster_text": "Test poster"},
            "processing_time": 1.25,
        }
    }
    vision, processing_time = _extract_vision_override(payload)

    assert vision == {"poster_text": "Test poster"}
    assert processing_time == 1.25


def test_vision_has_extractable_event_data_rejects_empty_output() -> None:
    assert (
        _vision_has_extractable_event_data(
            {
                "poster_text": "",
                "events": [
                    {
                        "title": "",
                        "datetime": "",
                        "location": "",
                        "performers": [],
                        "datetimes": [],
                    }
                ],
            }
        )
        is False
    )


def test_vision_has_extractable_event_data_accepts_datetime() -> None:
    assert (
        _vision_has_extractable_event_data(
            {
                "poster_text": "",
                "events": [{"title": "", "datetime": "2026-02-24 16:00", "location": ""}],
            }
        )
        is True
    )


def test_canonical_events_for_apply_prefers_search_blob_fields() -> None:
    events = _canonical_events_for_apply(
        vision_result={
            "events": [
                {
                    "title": "Incorrect Title",
                    "location": "Amsterdam",
                    "datetime": "2026-04-04T10:00:00+02:00",
                    "schedule": ["Saturday, 4 April 2026"],
                    "time_info": ["10:00"],
                    "description": "Fallback description",
                    "pricing": {"is_free": False, "price_range": "20 EUR"},
                }
            ]
        },
        search_blob={
            "title": "Eggshibition 2026",
            "date": "Saturday, 4 April 2026",
            "time": "14:00-23:00",
            "event_datetime": "2026-04-04T14:00:00+02:00",
            "event_datetimes": ["2026-04-04T14:00:00+02:00"],
            "venue_name": "VOGELFREI",
            "venue_address": "Nijverheidsweg 6, Utrecht",
            "participants": ["DJ Example"],
            "description": "Search blob description",
            "pricing": {"is_free": True, "price_range": "Free"},
        },
    )

    assert len(events) == 1
    assert events[0]["title"] == "Eggshibition 2026"
    assert events[0]["location"] == "VOGELFREI, Nijverheidsweg 6, Utrecht"
    assert events[0]["time_info"] == ["14:00-23:00", "10:00"]
    assert events[0]["datetime"] == "2026-04-04T14:00:00+02:00"
    assert events[0]["description"] == "Search blob description"
    assert events[0]["pricing"] == {"is_free": True, "price_range": "Free"}


def test_event_type_for_apply_prefers_search_blob_event_type() -> None:
    event_type = _event_type_for_apply(
        search_blob={"event_type": "exhibition", "type_tags": ["community"]},
        vision_result={"vision_context": {"event_type": "festival"}},
    )
    assert event_type == "exhibition"

    fallback_event_type = _event_type_for_apply(
        search_blob={},
        vision_result={"vision_context": {"event_type": "festival"}},
    )
    assert fallback_event_type == "festival"


def test_validated_staged_media_path_allows_local_url_in_local_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "local_mode", True)
    monkeypatch.setattr(settings, "allow_local_urls", False)
    monkeypatch.setattr(settings, "supabase_url", "http://127.0.0.1:54321")
    monkeypatch.setattr(settings, "drafts_bucket_name", "drafts")
    monkeypatch.setattr(settings, "supabase_storage_bucket", "drafts")

    url = "http://127.0.0.1:54321/storage/v1/object/public/drafts/agentic/test.jpg"
    assert (
        _validated_staged_media_path(url, field_name="primary media path") == url
    )


@pytest.mark.asyncio
async def test_download_to_temp_uses_supabase_service_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "supabase_url", "http://127.0.0.1:54321")
    monkeypatch.setattr(settings, "supabase_secret_key", "secret")
    monkeypatch.setattr(settings, "drafts_bucket_name", "drafts")
    monkeypatch.setattr(settings, "supabase_storage_bucket", "drafts")

    calls: list[tuple[str, dict[str, str] | None]] = []

    class DummyClient:
        async def __aenter__(self) -> "DummyClient":
            return self

        async def __aexit__(self, exc_type, exc, tb) -> None:  # type: ignore[override]
            return None

        async def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
            calls.append((url, headers))
            request = httpx.Request("GET", url)
            return httpx.Response(200, request=request, content=b"ok")

    monkeypatch.setattr(prepared_bundle.httpx, "AsyncClient", lambda timeout=30.0: DummyClient())

    supabase_path = "supabase://drafts/agentic/test.jpg"
    temp_path = await _download_to_temp(supabase_path, suffix=".jpg")

    assert calls[0][0] == "http://127.0.0.1:54321/storage/v1/object/drafts/agentic/test.jpg"
    assert calls[0][1] is not None
    assert calls[0][1]["Authorization"] == "Bearer secret"
    assert Path(temp_path).read_bytes() == b"ok"


def test_resolve_primary_image_source_video_uses_preview(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "gcs_bucket_name", "test-bucket")
    source, suffix = _resolve_primary_image_source(
        {
            "media_type": "video",
            "preview_path": "gs://test-bucket/preview.jpg",
            "storage_path": "gs://test-bucket/video.mp4",
        }
    )
    assert source == "gs://test-bucket/preview.jpg"
    assert suffix == ".jpg"


def test_resolve_primary_image_source_video_requires_preview() -> None:
    try:
        _resolve_primary_image_source({"media_type": "video", "storage_path": "x"})
    except ValueError as exc:
        assert "preview_path" in str(exc)
    else:
        raise AssertionError("Expected ValueError for missing preview_path")


def test_resolve_primary_image_source_image_prefers_storage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "gcs_bucket_name", "test-bucket")
    source, suffix = _resolve_primary_image_source(
        {"media_type": "image", "storage_path": "gs://test-bucket/foo.png"}
    )
    assert source == "gs://test-bucket/foo.png"
    assert suffix == ".png"


def test_resolve_primary_image_source_uses_explicit_suffix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "gcs_bucket_name", "test-bucket")
    source, suffix = _resolve_primary_image_source(
        {
            "media_type": "image",
            "storage_path": "gs://test-bucket/foo.png",
            "suffix": ".jpg",
        }
    )
    assert source == "gs://test-bucket/foo.png"
    assert suffix == ".jpg"


def test_resolve_primary_image_source_rejects_untrusted_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "gcs_bucket_name", "test-bucket")
    with pytest.raises(ValueError):
        _resolve_primary_image_source(
            {"media_type": "image", "storage_path": "gs://other-bucket/foo.png"}
        )


def test_validate_media_items_parses_sort_order() -> None:
    items, primary = _validate_media_items(
        [
            {
                "media_type": "image",
                "storage_path": "gs://test-bucket/foo.png",
                "is_primary": True,
                "sort_order": "2",
            }
        ]
    )
    assert items[0]["sort_order"] == 2
    assert primary["media_type"] == "image"


def test_validate_media_items_rejects_bad_media_type() -> None:
    with pytest.raises(ValueError):
        _validate_media_items([{"media_type": "audio", "is_primary": True}])


def test_validate_media_items_rejects_negative_sort_order() -> None:
    with pytest.raises(ValueError):
        _validate_media_items(
            [
                {
                    "media_type": "image",
                    "storage_path": "gs://test-bucket/foo.png",
                    "is_primary": True,
                    "sort_order": -1,
                }
            ]
        )


def test_extract_script_urls_strips_trailing_punctuation() -> None:
    script = "Tickets: https://example.com/event)."
    assert _extract_script_urls(script) == {"https://example.com/event"}


@pytest.mark.asyncio
async def test_apply_does_not_fail_on_unlisted_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "local_mode", True)
    script = f"{VALID_PULSE_SCRIPT}\nhttps://unknown.example.com"
    result = await apply_prepared_bundle(
        prepared_bundle={
            "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
            "run_id": "run-1",
            "apply_payload": {
                "compiled_pulse_script": script,
                "region": "US",
            },
        },
        run_id="run-1",
        user_email="user@example.com",
        publish=True,
        force_create=False,
        final_pulse_script=None,
        final_overrides=None,
        db_pool=None,  # type: ignore[arg-type]
    )
    assert result.status == "failed"
    assert result.errors
    assert "Missing embedding_vector" in result.errors[0]


@pytest.mark.asyncio
async def test_apply_rejects_overrides_without_script(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "local_mode", True)
    result = await apply_prepared_bundle(
        prepared_bundle={
            "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
            "run_id": "run-1",
            "apply_payload": {},
        },
        run_id="run-1",
        user_email="user@example.com",
        publish=True,
        force_create=False,
        final_pulse_script=None,
        final_overrides={"title": "Updated"},
        db_pool=None,  # type: ignore[arg-type]
    )
    assert result.status == "failed"
    assert result.errors
    assert "final_overrides" in result.errors[0]


@pytest.mark.asyncio
async def test_apply_rejects_mismatched_run_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "local_mode", True)
    result = await apply_prepared_bundle(
        prepared_bundle={
            "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
            "run_id": "run-2",
            "apply_payload": {},
        },
        run_id="run-1",
        user_email="user@example.com",
        publish=True,
        force_create=False,
        final_pulse_script=None,
        final_overrides=None,
        db_pool=None,  # type: ignore[arg-type]
    )
    assert result.status == "failed"
    assert result.errors
    assert "run_id" in result.errors[0]


@pytest.mark.asyncio
async def test_apply_rejects_embedding_dim_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "local_mode", True)
    monkeypatch.setattr(settings, "embedding_dim", 3)
    result = await apply_prepared_bundle(
        prepared_bundle={
            "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
            "run_id": "run-1",
            "inputs": {"ticketing_url": "https://tickets.tivolivredenburg.nl/event/123"},
            "apply_payload": {
                "compiled_pulse_script": VALID_PULSE_SCRIPT,
                "embedding_vector": [0.1, 0.2],
                "region": "US",
            },
        },
        run_id="run-1",
        user_email="user@example.com",
        publish=True,
        force_create=False,
        final_pulse_script=None,
        final_overrides=None,
        db_pool=None,  # type: ignore[arg-type]
    )
    assert result.status == "failed"
    assert result.errors
    assert "embedding_vector length" in result.errors[0]


@pytest.mark.asyncio
async def test_apply_rejects_text_hash_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "local_mode", True)
    monkeypatch.setattr(settings, "embedding_dim", 3)
    result = await apply_prepared_bundle(
        prepared_bundle={
            "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
            "run_id": "run-1",
            "inputs": {"ticketing_url": "https://tickets.tivolivredenburg.nl/event/123"},
            "apply_payload": {
                "compiled_pulse_script": VALID_PULSE_SCRIPT,
                "embedding_vector": [0.1, 0.2, 0.3],
                "text_hash": "deadbeef",
                "region": "US",
            },
        },
        run_id="run-1",
        user_email="user@example.com",
        publish=True,
        force_create=False,
        final_pulse_script=None,
        final_overrides=None,
        db_pool=None,  # type: ignore[arg-type]
    )
    assert result.status == "failed"
    assert result.errors
    assert "text_hash" in result.errors[0]
