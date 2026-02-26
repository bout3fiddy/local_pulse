"""Pub/Sub publishing utilities for ingestion."""

from __future__ import annotations

import logging
from typing import Any

from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


def _build_publisher_client() -> Any | None:
    """Create a Pub/Sub publisher client when dependency/runtime are available."""
    try:
        from google.cloud import pubsub_v1
    except Exception as exc:
        logger.error("google-cloud-pubsub unavailable: %s", exc)
        return None

    try:
        return pubsub_v1.PublisherClient()
    except Exception as exc:
        logger.warning("Failed to initialize Pub/Sub publisher client: %s", exc)
        return None


def publish_to_pubsub(poster_id: str, *, timeout_seconds: float) -> str | None:
    """Publish a message to Pub/Sub for enrichment triggering."""
    project_id = settings.gcp_project_id_raw
    if not project_id:
        logger.error("GCP project ID not configured")
        return None

    topic_name = settings.enrichment_topic

    publisher = _build_publisher_client()
    if publisher is None:
        return None

    try:
        topic_path = publisher.topic_path(project_id, topic_name)
        future = publisher.publish(topic_path, b"", poster_id=poster_id)
        return future.result(timeout=timeout_seconds)
    except Exception as exc:
        # Publishing failures should not block ingestion; best-effort trigger.
        logger.warning("Pub/Sub publish failed: %s", exc)
        return None
