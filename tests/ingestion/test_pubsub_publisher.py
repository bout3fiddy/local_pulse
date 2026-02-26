"""Tests for Pub/Sub publishing helpers."""

from unittest.mock import MagicMock, patch

from local_pulse.ingestion.core.pubsub_publisher import publish_to_pubsub


class TestPublishToPubsub:
    def test_publish_to_pubsub_success(self) -> None:
        mock_publisher = MagicMock()
        mock_future = MagicMock()
        mock_future.result.return_value = "msg-12345"
        mock_publisher.publish.return_value = mock_future
        mock_publisher.topic_path.return_value = "projects/test-project/topics/test-topic"

        with (
            patch(
                "local_pulse.ingestion.core.pubsub_publisher._build_publisher_client",
                return_value=mock_publisher,
            ),
            patch("local_pulse.ingestion.core.pubsub_publisher.settings.gcp_project_id_raw", new="test-project"),
            patch("local_pulse.ingestion.core.pubsub_publisher.settings.enrichment_topic", new="test-topic"),
        ):
            result = publish_to_pubsub("poster-uuid-123", timeout_seconds=2.0)

        assert result == "msg-12345"
        mock_publisher.topic_path.assert_called_once_with("test-project", "test-topic")
        mock_publisher.publish.assert_called_once()

    def test_publish_to_pubsub_missing_project_id(self) -> None:
        with patch("local_pulse.ingestion.core.pubsub_publisher.settings.gcp_project_id_raw", new=None):
            result = publish_to_pubsub("poster-uuid-123", timeout_seconds=2.0)

        assert result is None

    def test_publish_to_pubsub_missing_dependency(self) -> None:
        with (
            patch(
                "local_pulse.ingestion.core.pubsub_publisher._build_publisher_client",
                return_value=None,
            ),
            patch("local_pulse.ingestion.core.pubsub_publisher.settings.gcp_project_id_raw", new="test-project"),
            patch("local_pulse.ingestion.core.pubsub_publisher.settings.enrichment_topic", new="test-topic"),
        ):
            result = publish_to_pubsub("poster-uuid-123", timeout_seconds=2.0)

        assert result is None

    def test_publish_to_pubsub_publish_failure(self) -> None:
        mock_publisher = MagicMock()
        mock_publisher.topic_path.return_value = "projects/test-project/topics/test-topic"
        mock_publisher.publish.side_effect = Exception("Pub/Sub connection failed")

        with (
            patch(
                "local_pulse.ingestion.core.pubsub_publisher._build_publisher_client",
                return_value=mock_publisher,
            ),
            patch("local_pulse.ingestion.core.pubsub_publisher.settings.gcp_project_id_raw", new="test-project"),
            patch("local_pulse.ingestion.core.pubsub_publisher.settings.enrichment_topic", new="test-topic"),
        ):
            result = publish_to_pubsub("poster-uuid-123", timeout_seconds=2.0)

        assert result is None
