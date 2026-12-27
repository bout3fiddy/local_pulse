/**
 * `UPDATE posters.search_blob` helper for the publish path.
 *
 * GUARDRAIL: the canonical event→blob projection lives in
 * `../shared/search-blob/project.ts` and is imported here as
 * `projectEventToBlob`. The edit PATCH path calls the same projection
 * (via `services/edit/search-blob-adapter.ts`) so publish and edit
 * cannot drift on which keys the blob carries or how the derived
 * `artists`/`participants` arrays are assembled.
 */

import type { TransactionSql } from "postgres";

import type { DateRange, EventDraftData } from "@localpulse/api-contracts";

import type { SearchBlob } from "../shared/search-blob/pure";
import {
  projectEventToBlob,
  type ProjectEventInput,
} from "../shared/search-blob/project";

/** One range as stored; `weekdays` and `except` only when it is a run. */
export function toStoredRange(range: DateRange): Record<string, unknown> {
  return {
    start: range.start,
    stop: range.stop ?? null,
    ...(range.weekdays ? { weekdays: range.weekdays } : {}),
    ...(range.except && range.except.length > 0 ? { except: range.except } : {}),
  };
}

export interface BuildPublishSearchBlobArgs {
  readonly data: EventDraftData;
  readonly tags: readonly string[];
  readonly ticketingUrl: string | null;
}

/**
 * Build the publish-path `search_blob` payload by adapting the
 * canonical `EventDraftData` into the pure builder's input shape. All
 * business logic lives in the shared pure helper.
 */
export function buildPublishSearchBlob(
  args: BuildPublishSearchBlobArgs,
): SearchBlob {
  const { data } = args;
  const starts = (data.event_datetime_ranges ?? []).map((r) => r.start);

  const input: ProjectEventInput = {
    title: data.title,
    description: data.description ?? null,
    description_paragraphs: data.description_paragraphs ?? [],
    venue_name: data.venue_name,
    venue_city: data.venue_city ?? null,
    venue_country: data.venue_country ?? null,
    event_type: data.event_type ?? null,
    performers: data.performers ?? [],
    tags: Array.from(args.tags),
    lineup_text: data.lineup_text ?? null,
    ticketing_url: args.ticketingUrl,
    pricing:
      data.pricing !== null && data.pricing !== undefined
        ? (data.pricing as unknown as Record<string, unknown>)
        : null,
    event_datetime: starts[0] ?? null,
    event_datetimes: starts,
    event_datetime_ranges: (data.event_datetime_ranges ?? []).map(toStoredRange),
    embed_urls: (data.embed_urls ?? []).map(
      (e) => ({ url: e.url, platform: e.platform }) as Record<string, unknown>,
    ),
    is_cancelled: Boolean(data.is_cancelled),
    is_sold_out: Boolean(data.is_sold_out),
    is_postponed: Boolean(data.is_postponed),
    start_time_unknown: Boolean(data.start_time_unknown),
  };
  const entities = (data.entities ?? []).map((e) => ({
    name: e.name,
    entity_type: e.entity_type,
  }));

  return projectEventToBlob(input, entities);
}

/**
 * Persist the newly-built `search_blob` to the poster row. Runs on the
 * caller's transaction connection — publish MUST NOT acquire a separate
 * pool client here.
 *
 * GUARDRAIL: pass `args.blob` as a plain object; `postgres.js` auto-encodes
 * JS objects to jsonb. Passing `JSON.stringify(args.blob)` here would be
 * double-encoded by the driver into a jsonb *string* (scalar) — which
 * silently breaks every `search_blob->>` lookup downstream (landing-grid
 * sort, FTS tsvector, trgm filters) and trips `jsonb_set` with "cannot
 * set path in scalar" on the next edit PATCH.
 */
export async function writePosterSearchBlob(
  conn: TransactionSql,
  args: { posterId: string; blob: SearchBlob },
): Promise<void> {
  await conn.unsafe(
    `
      UPDATE posters
      SET search_blob = $1,
          updated_at = NOW()
      WHERE poster_id = $2
    `,
    [args.blob, args.posterId] as unknown as never[],
  );
}
