import pytest

from apps.agent.pipeline.prepared_bundle import (
    PREPARED_BUNDLE_SCHEMA_VERSION,
    _extract_script_urls,
    _validate_media_items,
    _resolve_primary_image_source,
    _validate_script_url_provenance,
    apply_prepared_bundle,
)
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


def test_validate_script_url_provenance_allows_evidence_url() -> None:
    script = "- **Ticketing:** https://known.example.com"
    prepared_bundle = {
        "evidence": {"sources": [{"url": "https://known.example.com", "snippets": []}]},
        "inputs": {},
    }
    payload = {"vision_result": {}, "enriched_entities": [], "ingestion_metadata": {}}
    assert (
        _validate_script_url_provenance(
            pulse_script=script,
            prepared_bundle=prepared_bundle,
            payload=payload,
        )
        == []
    )


def test_validate_script_url_provenance_flags_unknown_url() -> None:
    script = "https://unknown.example.com"
    prepared_bundle = {
        "evidence": {"sources": [{"url": "https://known.example.com", "snippets": []}]},
        "inputs": {},
    }
    payload = {"vision_result": {}, "enriched_entities": [], "ingestion_metadata": {}}
    assert _validate_script_url_provenance(
        pulse_script=script,
        prepared_bundle=prepared_bundle,
        payload=payload,
    ) == ["https://unknown.example.com"]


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
