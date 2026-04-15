"""Service layer for poster like operations.

Wraps ``LikeRepository`` with request-side concerns (logging, enrichment,
batch capping) so route handlers can depend on a narrow interface via
FastAPI ``Depends()`` instead of the global ``db`` facade.
"""

import html as html_mod
import logging
from typing import Any

from local_pulse.public_runtime.constants import MAX_LIKE_STATUS_BATCH
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.repositories.like_repository import LikeRepository
from local_pulse.public_runtime.utils.json_utils import parse_json_field
from local_pulse.public_runtime.utils.perf_logging import log_timing, start_timer

logger = logging.getLogger(__name__)


class LikeService:
    """Poster like use-cases for public runtime routes."""

    def __init__(self, repo: LikeRepository) -> None:
        self._repo = repo

    async def get_like(self, user_id: str, poster_id: str) -> dict[str, Any] | None:
        """Check if user has liked a poster."""
        return await self._repo.fetch_like(user_id, poster_id)

    async def toggle_like(self, user_id: str, poster_id: str) -> tuple[bool, dict[str, Any] | None]:
        """Atomically toggle like status."""
        liked, record = await self._repo.toggle_like(user_id, poster_id)
        if liked:
            logger.info("User %s... liked poster %s...", user_id[:8], poster_id[:8])
        else:
            logger.info("User %s... unliked poster %s...", user_id[:8], poster_id[:8])
        return liked, record

    async def delete_like(self, user_id: str, poster_id: str) -> bool:
        """Delete a like for a poster."""
        deleted = await self._repo.delete_like(user_id, poster_id)
        if deleted:
            logger.info("User %s... unliked poster %s...", user_id[:8], poster_id[:8])
        return deleted

    async def get_user_likes(self, user_id: str) -> list[dict[str, Any]]:
        """Get all posters liked by a user, enriched with display fields."""
        rows_start = start_timer()
        rows = await self._repo.fetch_user_likes(user_id)
        log_timing(logger=logger, label="db.users.likes.rows", start=rows_start)

        results: list[dict[str, Any]] = []
        for row in rows:
            search_blob = parse_json_field(row.get("search_blob"))
            raw_title = search_blob.get("title") if isinstance(search_blob, dict) else None
            title = html_mod.unescape(raw_title) if raw_title else None
            event_datetime = (
                search_blob.get("event_datetime") if isinstance(search_blob, dict) else None
            )
            raw_location = (
                search_blob.get("venue_address") if isinstance(search_blob, dict) else None
            )
            location = html_mod.unescape(raw_location) if raw_location else None

            results.append(
                {
                    "poster_id": row["poster_id"],
                    "title": title,
                    "event_datetime": event_datetime,
                    "location": location,
                    "liked_at": row["liked_at"],
                }
            )

        return results

    async def get_poster_like_count(self, poster_id: str) -> int:
        """Get total number of likes for a poster."""
        return await self._repo.fetch_like_count(poster_id)

    async def get_like_status_batch(
        self,
        poster_ids: list[str],
        *,
        user_id: str | None,
    ) -> dict[str, dict[str, Any]]:
        """Fetch like status + counts for a batch of posters."""
        if not poster_ids:
            return {}

        unique_ids = list(dict.fromkeys(poster_ids))[:MAX_LIKE_STATUS_BATCH]

        counts = await self._repo.fetch_like_counts(unique_ids)
        liked_ids = await self._repo.fetch_user_like_ids(user_id, unique_ids) if user_id else set()

        return {
            poster_id: {
                "liked": poster_id in liked_ids,
                "count": counts.get(poster_id, 0),
            }
            for poster_id in unique_ids
        }


def get_like_service() -> LikeService:
    """FastAPI dependency provider for ``LikeService``.

    Constructs a service bound to the live database pool on each request.
    Construction cost is negligible (one attribute assignment on the repo).
    """
    if db.pool is None:
        raise RuntimeError("Database pool not initialized. Call db.connect() first.")
    return LikeService(LikeRepository(db.pool))
