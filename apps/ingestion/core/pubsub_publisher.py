"""Pub/Sub publishing utilities for ingestion."""

from __future__ import annotations

import logging
import os

from google.cloud import pubsub_v1

from apps.shared.constants import DEFAULT_GCP_TOPIC

logger = logging.getLogger(__name__)


def publish_to_pubsub(poster_id: str, *, timeout_seconds: float) -> str | None:
    """Publish a message to Pub/Sub for enrichment triggering."""
    project_id = os.getenv("GCP_PROJECT_ID")
    if not project_id:
        logger.error("GCP_PROJECT_ID environment variable not set")
        return None

    topic_name = os.getenv("ENRICHMENT_TOPIC", DEFAULT_GCP_TOPIC)

    try:
        publisher = pubsub_v1.PublisherClient()
        topic_path = publisher.topic_path(project_id, topic_name)
        future = publisher.publish(topic_path, b"", poster_id=poster_id)
        return future.result(timeout=timeout_seconds)
    except Exception as exc:
        # Publishing failures should not block ingestion; best-effort trigger.
        logger.warning("Pub/Sub publish failed: %s", exc)
        return None
