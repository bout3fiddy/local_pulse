"""
Compiler Repository - Database Operations for Pulse Script Compilation

Purpose:
    Provides data access layer for the Pulse Script compiler, handling all
    database reads and writes related to compilation.

Design Principles:
    - DIP: Compiler depends on this abstraction, not direct DB access
    - SRP: Single responsibility - database operations only
    - Reusable: Can be used by any component needing compiler-related data access
"""

import json
import logging
from typing import Any, Optional

import asyncpg

logger = logging.getLogger(__name__)


class CompilerRepository:
    """
    Repository for Pulse Script compiler database operations.

    Handles:
    - Loading context documents from vision_analysis
    - Storing compiled Pulse Scripts to posters
    - Managing poster compilation status
    - Storing search blobs for event discovery
    """

    def __init__(self, db_pool: asyncpg.Pool):
        """
        Initialize compiler repository.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        self.db_pool = db_pool

    async def get_existing_pulse_script(self, poster_id: str) -> Optional[str]:
        """
        Check if poster already has compiled Pulse Script.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Existing Pulse Script or None
        @rtype: Optional[str]
        """
        query = """
            SELECT compiled_pulse_script
            FROM posters
            WHERE poster_id = $1 AND compiled_pulse_script IS NOT NULL
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        return row["compiled_pulse_script"] if row else None

    async def load_context_document(self, poster_id: str) -> Optional[str]:
        """
        Load context document from vision_analysis.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Context document string or None
        @rtype: Optional[str]
        """
        query = """
            SELECT context_document
            FROM vision_analysis
            WHERE poster_id = $1
        """

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row or not row["context_document"]:
            return None

        return row["context_document"]

    async def store_pulse_script(self, poster_id: str, pulse_script: str) -> None:
        """
        Store compiled Pulse Script to posters table.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param pulse_script: Compiled Pulse Script markdown
        @type pulse_script: str
        """
        query = """
            UPDATE posters
            SET compiled_pulse_script = $1,
                compiled_at = NOW(),
                updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, pulse_script, poster_id)

        logger.debug(f"Stored Pulse Script for poster_id={poster_id}")

    async def store_search_blob(self, poster_id: str, search_blob: dict[str, Any]) -> None:
        """
        Store search blob for event discovery.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param search_blob: Extracted search data (title, venue_city, etc.)
        @type search_blob: dict[str, Any]
        """
        if not search_blob or not search_blob.get("title"):
            logger.warning(f"Could not store search_blob for poster_id={poster_id} - missing title")
            return

        query = """
            UPDATE posters
            SET search_blob = $1::jsonb, updated_at = NOW()
            WHERE poster_id = $2
        """
        async with self.db_pool.acquire() as conn:
            await conn.execute(query, json.dumps(search_blob), poster_id)

        logger.info(
            f"   Stored search_blob: title='{search_blob.get('title')}', "
            f"city='{search_blob.get('venue_city')}'"
        )

    async def update_poster_status(self, poster_id: str, status: str) -> None:
        """
        Update poster status in database.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param status: New status value
        @type status: str
        """
        query = """
            UPDATE posters
            SET status = $1, updated_at = NOW()
            WHERE poster_id = $2
        """

        async with self.db_pool.acquire() as conn:
            await conn.execute(query, status, poster_id)

        logger.info(f"   Status updated to: {status}")
