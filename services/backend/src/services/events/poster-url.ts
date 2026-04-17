/**
 * Poster URL builder + poster_media row mapper.
 *
 * Thin re-export of `services/drafts/published-storage.ts::buildPublishedUrl`
 * (canonical home) + the poster_media row → `PosterMedia` mapper. WP-08
 * moved the URL helpers to a shared location so WP-07 / WP-09 share a
 * single implementation; this file keeps the `buildPosterUrl` name to
 * avoid touching every existing caller.
 */

import type { PosterMedia } from "@localpulse/api-contracts";

import { buildPublishedUrl } from "../drafts/published-storage";

export function buildPosterUrl(filePath: string | null | undefined): string {
  return buildPublishedUrl(filePath);
}

// ---------------------------------------------------------------------------
// poster_media row → PosterMedia
// ---------------------------------------------------------------------------

export type PosterMediaOut = PosterMedia;

export interface PosterMediaRow {
  id: string | number;
  poster_id: string;
  media_type: string;
  storage_path: string | null;
  preview_path: string | null;
  sort_order: number | null;
  is_primary: boolean | null;
  width: number | null;
  height: number | null;
  duration_seconds: number | null;
}

export function toPosterMedia(row: PosterMediaRow): PosterMediaOut {
  return {
    id: String(row.id),
    poster_id: String(row.poster_id),
    media_type: row.media_type as PosterMedia["media_type"],
    storage_path: row.storage_path,
    preview_path: row.preview_path,
    sort_order: Number(row.sort_order ?? 0),
    is_primary: Boolean(row.is_primary),
    width: row.width ?? null,
    height: row.height ?? null,
    duration_seconds:
      row.duration_seconds !== null && row.duration_seconds !== undefined
        ? Number(row.duration_seconds)
        : null,
    media_url: row.storage_path ? buildPosterUrl(row.storage_path) : null,
    preview_url: row.preview_path ? buildPosterUrl(row.preview_path) : null,
  };
}

export function groupMediaByPoster(
  rows: readonly PosterMediaRow[],
): Map<string, PosterMediaOut[]> {
  const out = new Map<string, PosterMediaOut[]>();
  for (const row of rows) {
    const key = String(row.poster_id);
    const bucket = out.get(key) ?? [];
    bucket.push(toPosterMedia(row));
    out.set(key, bucket);
  }
  return out;
}
