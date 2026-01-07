"""Tests for Pub/Sub publishing helpers."""

import os
from unittest.mock import MagicMock, patch

from apps.ingestion.core.pubsub_publisher import publish_to_pubsub


class TestPublishToPubsub:
    def test_publish_to_pubsub_success(self) -> None:
        with patch.dict(
            os.environ,
            {"GCP_PROJECT_ID": "test-project", "ENRICHMENT_TOPIC": "test-topic"},
            clear=True,
        ):
            with patch("apps.ingestion.core.pubsub_publisher.pubsub_v1.PublisherClient") as mock_client:
                mock_publisher = MagicMock()
                mock_future = MagicMock()
                mock_future.result.return_value = "msg-12345"
                mock_publisher.publish.return_value = mock_future
                mock_publisher.topic_path.return_value = "projects/test-project/topics/test-topic"
                mock_client.return_value = mock_publisher

                result = publish_to_pubsub("poster-uuid-123", timeout_seconds=2.0)

        assert result == "msg-12345"

    def test_publish_to_pubsub_missing_project_id(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            result = publish_to_pubsub("poster-uuid-123", timeout_seconds=2.0)

        assert result is None

    def test_publish_to_pubsub_publish_failure(self) -> None:
        with patch.dict(
            os.environ,
            {"GCP_PROJECT_ID": "test-project", "ENRICHMENT_TOPIC": "test-topic"},
            clear=True,
        ):
            with patch("apps.ingestion.core.pubsub_publisher.pubsub_v1.PublisherClient") as mock_client:
                mock_publisher = MagicMock()
                mock_publisher.topic_path.return_value = "projects/test-project/topics/test-topic"
                mock_publisher.publish.side_effect = Exception("Pub/Sub connection failed")
                mock_client.return_value = mock_publisher

                result = publish_to_pubsub("poster-uuid-123", timeout_seconds=2.0)

        assert result is None
