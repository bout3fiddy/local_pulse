/**
 * Poster + event inserts for the publish path.
 *
 *   - `upsertPoster` runs `INSERT INTO posters ... ON CONFLICT (text_hash)
 *     DO UPDATE ...` — idempotent on content hash.
 *   - `insertEvent` runs `INSERT INTO events ...` for the event row.
 *
 * GUARDRAILS:
 *   - SET-clause columns on the `ON CONFLICT (text_hash)` upsert are
 *     (file_path, user_provided_urls, location_hint, ticketing_url,
 *     status, published, updated_at).
 *   - The publish path always writes `POSTER_STATUS_COMPILED` +
 *     `published = TRUE`. The legacy enrichment-era status filter is
 *     gone.
 *   - The events INSERT is a fixed 17-column shape; `is_safe` is a
 *     constant `TRUE` (enrichment safety moderation was removed).
 */

import type { TransactionSql } from "postgres";

import type { EventDraftData } from "@localpulse/api-contracts";
import { POSTER_STATUS_COMPILED } from "../../shared/status-constants";

import { PublishError } from "./errors";
import type { LockedDraft } from "./draft-select";

export interface UpsertPosterArgs {
  readonly draft: LockedDraft;
  readonly contentHash: string;
  readonly userProvidedUrls: string[] | null;
}

/**
 * `INSERT INTO posters ... ON CONFLICT (text_hash) DO UPDATE ...`.
 * Returns the resulting `poster_id`.
 */
export async function upsertPoster(
  conn: TransactionSql,
  args: UpsertPosterArgs,
): Promise<string> {
  const eventData = args.draft.event_data;
  const locationHint =
    (eventData["venue_city"] as string | null | undefined) ??
    (eventData["venue_name"] as string | null | undefined) ??
    null;
  const ticketingUrl = (eventData["ticketing_url"] as string | null | undefined) ?? null;

  const rows = (await conn.unsafe(
    `
      INSERT INTO posters (
        text_hash,
        file_path,
        processing_date,
        total_processing_time,
        status,
        user_provided_urls,
        location_hint,
        ticketing_url,
        uploaded_by,
        published
      ) VALUES ($1, $2, NOW(), $3::interval, $4, $5, $6, $7, $8, TRUE)
      ON CONFLICT (text_hash) DO UPDATE SET
        file_path = EXCLUDED.file_path,
        user_provided_urls = EXCLUDED.user_provided_urls,
        location_hint = EXCLUDED.location_hint,
        ticketing_url = EXCLUDED.ticketing_url,
        status = EXCLUDED.status,
        published = TRUE,
        updated_at = NOW()
      RETURNING poster_id
    `,
    [
      args.contentHash,
      args.draft.primary_media_path,
      "0 seconds", // total_processing_time interval
      POSTER_STATUS_COMPILED,
      args.userProvidedUrls,
      locationHint,
      ticketingUrl,
      args.draft.user_email,
    ] as unknown as never[],
  )) as unknown as { poster_id: string }[];

  const row = rows[0];
  if (!row) {
    throw new PublishError(
      "Could not upsert poster row (DB write returned no row — likely a concurrent insert race or a unique-constraint conflict on slug+venue). Retry safe in 30s; if persistent, search for the existing event with `localpulse search`.",
    );
  }
  return String(row.poster_id);
}

// ---------------------------------------------------------------------------
// Event insert
// ---------------------------------------------------------------------------

export interface InsertEventArgs {
  readonly posterId: string;
  readonly data: EventDraftData;
  readonly tags: readonly string[];
}

function firstStart(data: EventDraftData): string | null {
  const range = data.event_datetime_ranges?.[0];
  return range ? range.start : null;
}

function allStarts(data: EventDraftData): string[] {
  return (data.event_datetime_ranges ?? []).map((r) => r.start);
}

/**
 * Insert the canonical `events` row. The INSERT writes a fixed 17-column
 * shape; `is_safe` is a constant `TRUE` (the enrichment-era safety
 * moderation path was removed — see ingestion/AGENTS.md).
 */
export async function insertEvent(
  conn: TransactionSql,
  args: InsertEventArgs,
): Promise<void> {
  const { data } = args;
  // See `services/publish/search-blob.ts` for the postgres.js jsonb footgun —
  // the payloads below stay as JS values, not JSON.stringify'd.
  const rangesPayload = (data.event_datetime_ranges ?? []).map((r) => ({
    start: r.start,
    stop: r.stop ?? null,
  }));
  const pricingPayload =
    data.pricing !== null && data.pricing !== undefined
      ? Object.fromEntries(
          Object.entries(data.pricing).filter(([, v]) => v !== null && v !== undefined),
        )
      : null;
  const embedUrlsPayload = data.embed_urls ?? [];

  const starts = allStarts(data);
  const primaryStart = firstStart(data);

  await conn.unsafe(
    `
      INSERT INTO events (
        poster_id,
        title,
        description,
        description_paragraphs,
        performers,
        event_datetime,
        event_datetimes,
        event_datetime_ranges,
        pricing,
        lineup_text,
        embed_urls,
        tags,
        event_type,
        is_cancelled,
        is_sold_out,
        is_postponed,
        is_safe
      ) VALUES (
        $1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9::jsonb,
        $10, $11::jsonb, $12, $13, $14, $15, $16, TRUE
      )
    `,
    [
      args.posterId,
      data.title,
      data.description ?? null,
      (data.description_paragraphs ?? []) as string[],
      (data.performers ?? []) as string[],
      primaryStart,
      starts,
      rangesPayload,
      pricingPayload,
      data.lineup_text ?? null,
      embedUrlsPayload,
      args.tags as string[],
      data.event_type ?? null,
      data.is_cancelled ?? false,
      data.is_sold_out ?? false,
      data.is_postponed ?? false,
    ] as unknown as never[],
  );
}
