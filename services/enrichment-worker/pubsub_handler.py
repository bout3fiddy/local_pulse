"""Pub/Sub payload parsing and handler orchestration primitives."""

from __future__ import annotations

import logging
from json import JSONDecodeError

from fastapi import Request
from pydantic import BaseModel, ValidationError

from local_pulse.pipeline.enrichment.local_runner import LocalEnrichmentRunner
from local_pulse.pipeline.enrichment.services.enrichment_service import PipelineStage
from local_pulse.pipeline.enrichment.utils.metrics import increment_metric

from .worker import EnrichmentWorker


async def parse_pubsub_payload(
    request: Request,
    *,
    payload_model: type[BaseModel],
    logger: logging.Logger,
) -> tuple[BaseModel | None, dict[str, object] | None]:
    """Parse and validate Pub/Sub push request payload."""

    try:
        body = await request.json()
    except JSONDecodeError as exc:
        logger.warning("⚠️  Invalid Pub/Sub JSON: %s", exc)
        increment_metric("invalid_pubsub_payload")
        return None, {"status": "ignored", "reason": "invalid_json"}

    try:
        payload = payload_model.model_validate(body)
    except ValidationError as exc:
        logger.warning("⚠️  Invalid Pub/Sub payload: %s", exc)
        increment_metric("invalid_pubsub_payload")

        is_missing_poster_id = any(
            error.get("loc") == ("message", "attributes", "poster_id")
            and error.get("type") == "missing"
            for error in exc.errors()
        )
        reason = "missing_poster_id" if is_missing_poster_id else "invalid_payload"
        return None, {"status": "ignored", "reason": reason}

    return payload, None


async def is_already_compiled(worker: EnrichmentWorker, poster_id: str) -> bool:
    """Check if poster is already compiled and should skip duplicate processing."""

    state = await worker.poster_repository.get_processing_state(poster_id)
    return state.is_compiled()


async def process_pubsub_push(
    *,
    request: Request,
    payload_model: type[BaseModel],
    runner: LocalEnrichmentRunner,
    worker: EnrichmentWorker,
    logger: logging.Logger,
) -> dict[str, object]:
    """Run parsed Pub/Sub message through enrichment pipeline orchestration."""

    payload, error_response = await parse_pubsub_payload(
        request=request,
        payload_model=payload_model,
        logger=logger,
    )
    if error_response:
        return error_response

    message = getattr(payload, "message", None)
    attributes = getattr(message, "attributes", None)
    poster_id_value = getattr(attributes, "poster_id", "")
    poster_id = str(poster_id_value)

    logger.info("📨 Received Pub/Sub message for poster_id=%s", poster_id)

    if await is_already_compiled(worker, poster_id):
        increment_metric("duplicate_pubsub")
        logger.info("Skipping duplicate Pub/Sub run for compiled poster_id=%s", poster_id)
        return {"status": "ignored", "reason": "already_compiled"}

    result = await runner.run(poster_id)
    if result.success:
        worker.stats["successful"] += 1
        return {"status": "success", **result.to_dict()}

    worker.stats["failed"] += 1
    if PipelineStage.VISION_ANALYSIS not in result.stages_completed:
        return {"status": "failed", **result.to_dict()}
    return {"status": "partial", **result.to_dict()}
