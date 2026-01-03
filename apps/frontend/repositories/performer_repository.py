"""
Performer repository for database operations.

@summary: Provides methods for creating and updating performer entities
with proper partial update support to prevent data loss.
"""

import json
import logging
from typing import Any

import asyncpg

from apps.frontend.repositories.base import PartialUpdateBuilder
from apps.shared.constants import DEFAULT_ENTITY_CONFIDENCE, PERFORMER_ENTITY_TYPES

logger = logging.getLogger(__name__)


class PerformerRepository:
    """
    Repository for performer entity database operations.

    Handles both creation and updates of performer entities with proper
    partial update support to preserve existing data when only some
    fields are provided.
    """

    @staticmethod
    def build_social_media_dict(performer_data: dict[str, Any]) -> dict[str, Any] | None:
        """
        Build social media dictionary from performer data.

        @type performer_data: Dict[str, Any]
        @param performer_data: Dictionary containing optional social media URLs

        @rtype: Optional[Dict[str, Any]]
        @return: Social media dict or None if no URLs provided
        """
        social_media = {}

        if performer_data.get("instagram_url"):
            social_media["instagram"] = {"url": performer_data["instagram_url"]}
        if performer_data.get("facebook_url"):
            social_media["facebook"] = {"url": performer_data["facebook_url"]}
        if performer_data.get("website_url"):
            social_media["website"] = {"url": performer_data["website_url"]}

        return social_media if social_media else None

    @staticmethod
    def build_spotify_dict(performer_data: dict[str, Any]) -> dict[str, Any] | None:
        """
        Build Spotify dictionary from performer data.

        @type performer_data: Dict[str, Any]
        @param performer_data: Dictionary containing optional spotify_url

        @rtype: Optional[Dict[str, Any]]
        @return: Spotify dict or None if no URL provided
        """
        if performer_data.get("spotify_url"):
            return {"url": performer_data["spotify_url"]}
        return None

    @staticmethod
    def _normalize_entity_id(entity_id: Any) -> Any:
        try:
            if isinstance(entity_id, str) and entity_id.isdigit():
                return int(entity_id)
        except (ValueError, TypeError):
            return entity_id
        return entity_id

    @staticmethod
    async def get_existing_entity(
        conn: asyncpg.Connection,
        entity_id: Any,
        poster_id: str,
    ) -> dict[str, Any] | None:
        """
        Fetch existing entity data for partial updates.

        @type conn: asyncpg.Connection
        @param conn: Database connection

        @type entity_id: Any
        @param entity_id: UUID or integer ID of the entity

        @type poster_id: str
        @param poster_id: UUID of the poster

        @rtype: Optional[Dict[str, Any]]
        @return: Existing entity data or None if not found
        """
        # Try to convert to int if it looks like an integer ID
        entity_id = PerformerRepository._normalize_entity_id(entity_id)

        row = await conn.fetchrow(
            """
            SELECT entity_id, name, entity_type, description,
                   social_media, spotify, confidence
            FROM entities
            WHERE entity_id = $1 AND poster_id = $2
        """,
            entity_id,
            poster_id,
        )

        return dict(row) if row else None

    @staticmethod
    async def update_performer(
        conn: asyncpg.Connection,
        entity_id: str,
        poster_id: str,
        performer_data: dict[str, Any],
        *,
        preserve_missing: bool = True,
    ) -> bool:
        """
        Update an existing performer entity with partial update support.

        When preserve_missing=True (default), fields not present in performer_data
        will be preserved from the existing entity. When False, missing fields
        will be set to None.

        @type conn: asyncpg.Connection
        @param conn: Database connection

        @type entity_id: str
        @param entity_id: UUID of the entity to update

        @type poster_id: str
        @param poster_id: UUID of the poster

        @type performer_data: Dict[str, Any]
        @param performer_data: Dictionary of fields to update. Keys present
            indicate explicit updates, missing keys are preserved (if preserve_missing=True)

        @type preserve_missing: bool
        @param preserve_missing: If True, missing fields preserve existing values.
            If False, missing fields are set to None.

        @rtype: bool
        @return: True if update was performed, False if entity not found

        @example:
            # Update only the name, preserve everything else
            await PerformerRepository.update_performer(
                conn, entity_id, poster_id,
                {'name': 'New Name'}
            )

            # Update name and description, preserve social_media/spotify
            await PerformerRepository.update_performer(
                conn, entity_id, poster_id,
                {'name': 'New Name', 'description': 'New bio'}
            )
        """
        # Name is required for updates (always provided)
        name = performer_data.get("name", "").strip()
        if not name:
            logger.warning(f"Cannot update performer {entity_id} without name")
            return False

        # Fetch existing entity if preserving missing fields
        existing = None
        if preserve_missing:
            existing = await PerformerRepository.get_existing_entity(conn, entity_id, poster_id)
            if not existing:
                logger.warning(
                    f"Entity {entity_id} not found for poster {poster_id}, cannot update"
                )
                return False

        # Build the update
        builder = PartialUpdateBuilder("entities")

        builder.add_field("name", name)

        # Entity type - use provided or preserve existing
        if "entity_type" in performer_data:
            builder.add_field("entity_type", performer_data["entity_type"])
        elif existing:
            builder.add_field("entity_type", existing["entity_type"])

        # Description - only update if explicitly provided in performer_data
        if "description" in performer_data:
            builder.add_field("description", performer_data["description"])
        elif existing:
            builder.add_field("description", existing["description"])

        # Social media - check if any social URL is provided
        has_social_update = any(
            [
                "instagram_url" in performer_data,
                "facebook_url" in performer_data,
                "website_url" in performer_data,
            ]
        )

        if has_social_update:
            social_media = PerformerRepository.build_social_media_dict(performer_data)
            builder.add_field(
                "social_media",
                json.dumps(social_media) if social_media else None,
                cast_type="::jsonb",
            )
        elif existing and existing.get("social_media"):
            # Preserve existing - asyncpg returns JSONB as string or dict
            existing_sm = existing["social_media"]
            if isinstance(existing_sm, dict):
                existing_sm = json.dumps(existing_sm)
            builder.add_field("social_media", existing_sm, cast_type="::jsonb")

        # Spotify - only update if explicitly provided
        if "spotify_url" in performer_data:
            spotify = PerformerRepository.build_spotify_dict(performer_data)
            builder.add_field(
                "spotify", json.dumps(spotify) if spotify else None, cast_type="::jsonb"
            )
        elif existing and existing.get("spotify"):
            existing_sp = existing["spotify"]
            if isinstance(existing_sp, dict):
                existing_sp = json.dumps(existing_sp)
            builder.add_field("spotify", existing_sp, cast_type="::jsonb")

        # Always update confidence for edited entities
        builder.add_field("confidence", DEFAULT_ENTITY_CONFIDENCE)

        # WHERE clause
        # Try to convert to int if it looks like an integer ID
        entity_id = PerformerRepository._normalize_entity_id(entity_id)

        builder.add_where("entity_id", entity_id)
        builder.add_where("poster_id", poster_id)

        sql, params = builder.build()

        if sql:
            await conn.execute(sql, *params)
            logger.info(f"✅ Updated performer {entity_id} (name: {name})")
            return True

        return False

    @staticmethod
    async def upsert_performer(
        conn: asyncpg.Connection,
        poster_id: str,
        performer_data: dict[str, Any],
    ) -> str:
        """
        Insert a new performer or update if exists (by name conflict).

        IMPORTANT: On conflict, only updates fields that are explicitly provided
        in performer_data. This prevents accidental data loss when re-adding
        an existing performer with incomplete data.

        @type conn: asyncpg.Connection
        @param conn: Database connection

        @type poster_id: str
        @param poster_id: UUID of the poster

        @type performer_data: Dict[str, Any]
        @param performer_data: Performer fields (name required, others optional)

        @rtype: str
        @return: Name of the upserted performer

        @raise ValueError: If name is missing or empty
        """
        name = performer_data.get("name", "").strip()
        if not name:
            raise ValueError("Performer name is required")

        entity_type = performer_data.get("entity_type", "Performer")
        description = performer_data.get("description")

        social_media = PerformerRepository.build_social_media_dict(performer_data)
        spotify = PerformerRepository.build_spotify_dict(performer_data)

        # Use COALESCE in ON CONFLICT to preserve existing data when new values are NULL
        # This prevents overwriting existing enriched data with empty values
        await conn.execute(
            """
            INSERT INTO entities (
                poster_id, name, entity_type, confidence,
                description, social_media, spotify
            ) VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7::jsonb)
            ON CONFLICT (poster_id, name, entity_type) DO UPDATE
            SET description = COALESCE($5, entities.description),
                social_media = COALESCE($6::jsonb, entities.social_media),
                spotify = COALESCE($7::jsonb, entities.spotify),
                confidence = $4
        """,
            poster_id,
            name,
            entity_type,
            DEFAULT_ENTITY_CONFIDENCE,
            description,
            json.dumps(social_media) if social_media else None,
            json.dumps(spotify) if spotify else None,
        )

        logger.info(f"✅ Upserted performer '{name}' for poster {poster_id}")
        return name

    @staticmethod
    async def insert_simple_performer(
        conn: asyncpg.Connection,
        poster_id: str,
        name: str,
    ) -> str:
        """
        Insert a simple performer by name only (no additional data).

        Uses DO NOTHING on conflict to preserve any existing enriched data.

        @type conn: asyncpg.Connection
        @param conn: Database connection

        @type poster_id: str
        @param poster_id: UUID of the poster

        @type name: str
        @param name: Performer name

        @rtype: str
        @return: Name of the inserted performer
        """
        name = name.strip()
        if not name:
            raise ValueError("Performer name is required")

        await conn.execute(
            """
            INSERT INTO entities (
                poster_id, name, entity_type, confidence
            ) VALUES ($1, $2, 'Performer', $3)
            ON CONFLICT (poster_id, name, entity_type) DO NOTHING
        """,
            poster_id,
            name,
            DEFAULT_ENTITY_CONFIDENCE,
        )

        logger.debug(f"Inserted simple performer '{name}' for poster {poster_id}")
        return name

    @staticmethod
    async def delete_performers(
        conn: asyncpg.Connection,
        poster_id: str,
        names: list[str],
    ) -> int:
        """
        Delete performers by name.

        @type conn: asyncpg.Connection
        @param conn: Database connection

        @type poster_id: str
        @param poster_id: UUID of the poster

        @type names: List[str]
        @param names: List of performer names to delete

        @rtype: int
        @return: Number of performers deleted
        """
        if not names:
            return 0

        result = await conn.execute(
            """
            DELETE FROM entities
            WHERE poster_id = $1
            AND name = ANY($2)
            AND entity_type = ANY($3)
        """,
            poster_id,
            names,
            list(PERFORMER_ENTITY_TYPES),
        )

        # Parse result like "DELETE 3" to get count
        count = int(result.split()[-1]) if result else 0
        logger.info(f"🗑️  Deleted {count} performers from poster {poster_id}")
        return count
