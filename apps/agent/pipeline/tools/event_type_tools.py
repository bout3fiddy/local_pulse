from __future__ import annotations

from apps.agent.storage.db import get_pool
from apps.pipeline.enrichment.services.vision_storage import VisionResultStorage


async def get_existing_event_types(*, database_url: str | None = None) -> list[str]:
    pool = await get_pool(database_url=database_url)
    try:
        storage = VisionResultStorage(pool)
        return await storage.get_existing_event_types()
    finally:
        await pool.close()


async def register_event_type(
    *,
    event_type: str,
    database_url: str | None = None,
) -> dict[str, str]:
    cleaned = str(event_type or "").strip()
    if not cleaned:
        raise ValueError("event_type is required")

    pool = await get_pool(database_url=database_url)
    try:
        storage = VisionResultStorage(pool)
        await storage.register_event_type(cleaned)
    finally:
        await pool.close()

    return {"event_type": cleaned, "status": "registered"}


__all__ = ["get_existing_event_types", "register_event_type"]
