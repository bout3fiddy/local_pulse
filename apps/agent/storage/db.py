from __future__ import annotations

import asyncpg

from apps.shared.database import DatabasePool


async def get_pool(
    *, application_name: str = "localpulse_agent", database_url: str | None = None
) -> asyncpg.Pool:
    """Create an asyncpg pool (shared settings + optional override)."""
    pool_manager = DatabasePool(
        database_url=database_url,
        application_name=application_name,
    )
    return await pool_manager.initialize()
