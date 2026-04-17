/**
 * Column-order contract and SQL fragments for `poster_media` queries.
 * Port of `shared/poster_media_columns.py`.
 */

export const POSTER_MEDIA_INSERT_COLUMNS = [
  "poster_id",
  "media_type",
  "storage_path",
  "preview_path",
  "sort_order",
  "is_primary",
  "width",
  "height",
  "duration_seconds",
] as const;

export const POSTER_MEDIA_SELECT_COLUMNS = [
  "id",
  ...POSTER_MEDIA_INSERT_COLUMNS,
] as const;

function renderColumnList(
  columns: readonly string[],
  alias: string | null = null,
): string {
  const prefix = alias ? `${alias}.` : "";
  return columns.map((column) => `${prefix}${column}`).join(",\n                ");
}

export function posterMediaInsertColumnsSql(): string {
  return renderColumnList(POSTER_MEDIA_INSERT_COLUMNS);
}

export function posterMediaSelectColumnsSql(alias: string | null = null): string {
  return renderColumnList(POSTER_MEDIA_SELECT_COLUMNS, alias);
}
