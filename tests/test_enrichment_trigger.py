"""Tests for ingestion enrichment trigger behavior."""

from unittest.mock import MagicMock, patch

from apps.ingestion.core.enrichment_trigger import EnrichmentTrigger

PUBLISH_TIMEOUT_SECONDS = 3.0


def _build_trigger() -> EnrichmentTrigger:
    return EnrichmentTrigger(
        db_pool=MagicMock(),
        cost_formatter=MagicMock(),
        pubsub_timeout=PUBLISH_TIMEOUT_SECONDS,
    )


def test_publish_to_pubsub_returns_true_on_success() -> None:
    trigger = _build_trigger()

    with patch(
        "apps.ingestion.core.enrichment_trigger.publish_to_pubsub",
        return_value="message-123",
    ) as mock_publish:
        result = trigger._publish_to_pubsub("poster-123")

    assert result is True
    mock_publish.assert_called_once_with("poster-123", timeout_seconds=PUBLISH_TIMEOUT_SECONDS)


def test_publish_to_pubsub_returns_false_on_failure() -> None:
    trigger = _build_trigger()

    with patch(
        "apps.ingestion.core.enrichment_trigger.publish_to_pubsub",
        return_value=None,
    ) as mock_publish:
        result = trigger._publish_to_pubsub("poster-999")

    assert result is False
    mock_publish.assert_called_once_with("poster-999", timeout_seconds=PUBLISH_TIMEOUT_SECONDS)
