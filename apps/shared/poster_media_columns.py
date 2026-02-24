"""Shared column-order contract and SQL fragments for ``poster_media`` queries."""

from __future__ import annotations

from collections.abc import Iterable

POSTER_MEDIA_INSERT_COLUMNS: tuple[str, ...] = (
    "poster_id",
    "media_type",
    "storage_path",
    "preview_path",
    "sort_order",
    "is_primary",
    "width",
    "height",
    "duration_seconds",
)

POSTER_MEDIA_SELECT_COLUMNS: tuple[str, ...] = ("id", *POSTER_MEDIA_INSERT_COLUMNS)


def _render_column_list(columns: Iterable[str], *, alias: str | None = None) -> str:
    prefix = f"{alias}." if alias else ""
    return ",\n                ".join(f"{prefix}{column}" for column in columns)


def poster_media_insert_columns_sql() -> str:
    return _render_column_list(POSTER_MEDIA_INSERT_COLUMNS)


def poster_media_insert_placeholders_sql() -> str:
    return ", ".join(f"${index}" for index, _ in enumerate(POSTER_MEDIA_INSERT_COLUMNS, start=1))


def poster_media_select_columns_sql(*, alias: str | None = None) -> str:
    return _render_column_list(POSTER_MEDIA_SELECT_COLUMNS, alias=alias)
