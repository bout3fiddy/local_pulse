"""Shared primitives for published storage migration scripts."""

from dataclasses import dataclass
from typing import Literal

import asyncpg

from local_pulse.shared.published_storage import (
    build_public_storage_url,
    extract_storage_key_from_public_url,
    is_public_storage_url_allowed,
)

ClassificationStatus = Literal[
    "allowed_hosted",
    "foreign_hosted",
    "local_key",
    "rewrite_candidate",
]
DraftPosterUrlAction = Literal["remove", "rewrite"]


@dataclass(frozen=True)
class StorageFieldRule:
    name: str
    select_sql: str
    update_sql: str
    json_path: tuple[str, ...] | None = None


@dataclass(frozen=True)
class StorageValueRow:
    rule: StorageFieldRule
    row_id: str
    value: str


@dataclass(frozen=True)
class ClassifiedStorageRow:
    row: StorageValueRow
    status: ClassificationStatus
    rewritten_value: str | None = None


PUBLISHED_STORAGE_RULES: tuple[StorageFieldRule, ...] = (
    StorageFieldRule(
        name="posters.file_path",
        select_sql="""
            SELECT poster_id::text AS row_id, file_path AS value
            FROM posters
            WHERE COALESCE(file_path, '') <> ''
        """,
        update_sql="UPDATE posters SET file_path = $1 WHERE poster_id = $2::uuid",
    ),
    StorageFieldRule(
        name="poster_media.storage_path",
        select_sql="""
            SELECT id::text AS row_id, storage_path AS value
            FROM poster_media
            WHERE COALESCE(storage_path, '') <> ''
        """,
        update_sql="UPDATE poster_media SET storage_path = $1 WHERE id = $2::uuid",
    ),
    StorageFieldRule(
        name="poster_media.preview_path",
        select_sql="""
            SELECT id::text AS row_id, preview_path AS value
            FROM poster_media
            WHERE COALESCE(preview_path, '') <> ''
        """,
        update_sql="UPDATE poster_media SET preview_path = $1 WHERE id = $2::uuid",
    ),
    StorageFieldRule(
        name="poster_drafts.metadata->poster_url",
        select_sql="""
            SELECT id::text AS row_id, metadata->>'poster_url' AS value
            FROM poster_drafts
            WHERE metadata ? 'poster_url'
              AND COALESCE(metadata->>'poster_url', '') <> ''
        """,
        update_sql="""
            UPDATE poster_drafts
            SET metadata = jsonb_set(metadata, '{poster_url}', to_jsonb($1::text), true)
            WHERE id = $2::uuid
        """,
        json_path=("poster_url",),
    ),
)


async def fetch_storage_rows(
    conn: asyncpg.Connection,
    *,
    rules: tuple[StorageFieldRule, ...] = PUBLISHED_STORAGE_RULES,
) -> list[StorageValueRow]:
    """Fetch all non-empty published storage values tracked by the migration."""
    rows: list[StorageValueRow] = []
    for rule in rules:
        for record in await conn.fetch(rule.select_sql):
            rows.append(
                StorageValueRow(
                    rule=rule,
                    row_id=str(record["row_id"]),
                    value=str(record["value"]),
                )
            )
    return rows


def classify_storage_row(
    row: StorageValueRow,
    *,
    allowed_base_urls: tuple[str, ...],
    rewrite_source_base_url: str | None = None,
    rewrite_destination_base_url: str | None = None,
    draft_poster_url_action: DraftPosterUrlAction = "remove",
) -> ClassifiedStorageRow:
    """Classify a stored value against the cutover rules."""
    value = row.value

    if value.startswith(("http://", "https://")):
        if rewrite_source_base_url and is_public_storage_url_allowed(
            value,
            (rewrite_source_base_url,),
        ):
            rewritten_value = None
            if row.rule.json_path is None or draft_poster_url_action == "rewrite":
                if rewrite_destination_base_url is None:
                    raise ValueError("rewrite destination base URL is required")
                object_key = extract_storage_key_from_public_url(value, rewrite_source_base_url)
                rewritten_value = build_public_storage_url(rewrite_destination_base_url, object_key)
            return ClassifiedStorageRow(
                row=row,
                status="rewrite_candidate",
                rewritten_value=rewritten_value,
            )

        if is_public_storage_url_allowed(value, allowed_base_urls):
            return ClassifiedStorageRow(row=row, status="allowed_hosted")

        return ClassifiedStorageRow(row=row, status="foreign_hosted")

    return ClassifiedStorageRow(row=row, status="local_key")


def build_classification_summary(
    rows: list[ClassifiedStorageRow],
) -> dict[str, dict[ClassificationStatus, int]]:
    """Aggregate classification counts by storage field."""
    summary: dict[str, dict[ClassificationStatus, int]] = {}
    for classified in rows:
        field_summary = summary.setdefault(
            classified.row.rule.name,
            {
                "allowed_hosted": 0,
                "foreign_hosted": 0,
                "local_key": 0,
                "rewrite_candidate": 0,
            },
        )
        field_summary[classified.status] += 1
    return summary


async def apply_rewrite_updates(
    conn: asyncpg.Connection,
    rows: list[ClassifiedStorageRow],
    *,
    draft_poster_url_action: DraftPosterUrlAction = "remove",
) -> int:
    """Apply rewrite updates for rows classified as rewrite candidates."""
    updated = 0
    for classified in rows:
        if classified.status != "rewrite_candidate":
            continue

        rule = classified.row.rule
        if rule.json_path is not None and draft_poster_url_action == "remove":
            await conn.execute(
                "UPDATE poster_drafts SET metadata = metadata - 'poster_url' WHERE id = $1::uuid",
                classified.row.row_id,
            )
        else:
            if classified.rewritten_value is None:
                raise ValueError(f"missing rewritten value for {rule.name} row {classified.row.row_id}")
            await conn.execute(rule.update_sql, classified.rewritten_value, classified.row.row_id)
        updated += 1
    return updated
