from __future__ import annotations

import asyncpg

from apps.shared.database import create_database_pool


async def get_pool(
    *, application_name: str = "localpulse_agentic_gateway", database_url: str | None = None
) -> asyncpg.Pool:
    """Create an asyncpg pool (shared settings + optional override)."""
    return await create_database_pool(application_name=application_name, database_url=database_url)
