/**
 * Synchronous publish service.
 *
 * TRANSACTIONAL INVARIANT:
 *   One `sql.begin(async (conn) => { ... })` wraps the entire handler.
 *   Every downstream call receives `conn` as its first argument. No
 *   helper may acquire its own pool client inside the transaction.
 *
 * STORAGE INVARIANT:
 *   - Draft-bucket → posters-bucket `copyObject` runs while the draft
 *     row lock is held (inside `sql.begin`). Copy failure raises and the
 *     transaction rolls back; the wrapper best-effort deletes any
 *     destination-bucket objects that already landed.
 *   - Draft-bucket deletes run AFTER commit. Failures are logged and
 *     swallowed — DB + posters bucket are already consistent.
 *
 * 409 DUPLICATE ENVELOPE:
 *   On a strong metadata match, `PublishDuplicateError` is thrown
 *   BEFORE the poster upsert fires. The route handler maps it to
 *       { detail: { code: "duplicate_event", message, details: { poster_id, event_url? } } }
 *   per `PublishDuplicateErrorSchema`.
 */

import type { Sql } from "postgres";

import {
  EventDraftDataSchema,
  type EventDraftData,
} from "@localpulse/api-contracts";

import { normalizeTags } from "@localpulse/api-contracts";

import type { AsyncStorageClient } from "../../storage/async";

import { findDuplicate, type DedupeOptions } from "./dedupe";
import { findSameStart, lockPublishes, type SameStartEvent } from "./same-start";
import {
  readDraftVenueSnapshot,
  selectDraftForUpdate,
  type DraftVenueSnapshot,
  type LockedDraft,
} from "./draft-select";
import {
  InvalidEventDataError,
  PublishDuplicateError,
} from "./errors";
import { normalizeEventStrings, normalizeString } from "./normalize-strings";
import { resolveVenueCity } from "./venue-resolver";
import { insertEntities } from "./entities-insert";
import { insertEvent, upsertPoster } from "./events-insert";
import { computeContentHash } from "./hash";
import {
  iterMediaKeys,
  promoteDraftMediaObjects,
  reparentMediaRows,
  rollbackPromotedObjects,
} from "./media";
import { cleanupPromotedDraftOriginals } from "./post-commit-cleanup";
import {
  buildPublishSearchBlob,
  writePosterSearchBlob,
} from "./search-blob";
import { buildEventUrl, resolveExistingEventUrl } from "./slug";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface PublishResult {
  readonly poster_id: string;
  readonly event_url: string;
  readonly is_duplicate: boolean;
  /** Look-alikes at the same moment; published anyway, worth a check. */
  readonly possible_duplicates: readonly SameStartEvent[];
}

export interface PublishOptions {
  readonly draftsBucket: string | null;
  readonly postersBucket: string | null;
  readonly dedupe: DedupeOptions;
}

export interface PublishDeps {
  readonly sql: Sql;
  readonly storage: AsyncStorageClient;
  readonly options: PublishOptions;
}

export interface PublishInput {
  readonly draftId: string;
  readonly userEmail: string;
}

// ---------------------------------------------------------------------------
// Primary-media bytes fetch (best-effort)
// ---------------------------------------------------------------------------

async function readPrimaryMediaBytes(
  storage: AsyncStorageClient,
  bucket: string | null,
  key: string,
): Promise<Uint8Array | null> {
  if (!bucket) return null;
  try {
    const payload = await storage.getObject(bucket, key);
    if (!payload) return null;
    const reader = payload.body.getReader();
    const chunks: Uint8Array[] = [];
    let total = 0;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      if (value) {
        chunks.push(value);
        total += value.byteLength;
      }
    }
    const out = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) {
      out.set(chunk, offset);
      offset += chunk.byteLength;
    }
    return out;
  } catch (err) {
    console.warn(
      `[publish] Failed to download primary draft media bytes for ${key}:`,
      err,
    );
    return null;
  }
}

// ---------------------------------------------------------------------------
// Dedupe-candidate shape (port `_build_ingestion_metadata`)
// ---------------------------------------------------------------------------

function collectUserProvidedUrls(data: EventDraftData): string[] | null {
  const urls: string[] = [];
  for (const embed of data.embed_urls ?? []) {
    if (embed.url) urls.push(embed.url);
  }
  return urls.length > 0 ? urls : null;
}

function buildDedupeCandidate(
  data: EventDraftData,
  userEmail: string,
  userUrls: readonly string[] | null,
): {
  readonly user_provided_urls: readonly string[] | null;
  readonly ticketing_url: string | null;
  readonly event_title: string | null;
  readonly event_datetime: string | null;
  readonly venue_name: string | null;
  readonly venue_city: string | null;
  readonly location_hint: string | null;
  readonly uploaded_by: string;
} {
  const range = data.event_datetime_ranges?.[0];
  return {
    user_provided_urls: userUrls,
    ticketing_url: data.ticketing_url ?? null,
    event_title: data.title,
    event_datetime: range ? range.start : null,
    venue_name: data.venue_name,
    venue_city: data.venue_city ?? null,
    location_hint: data.venue_city ?? null,
    uploaded_by: userEmail,
  };
}

function validateEventData(raw: Record<string, unknown>): EventDraftData {
  const parsed = EventDraftDataSchema.safeParse(raw);
  if (parsed.success) return parsed.data;
  throw new InvalidEventDataError(
    `Draft \`event_data\` failed schema validation (${parsed.error.issues.length} issue${parsed.error.issues.length === 1 ? "" : "s"}) — see \`details.errors[]\` for per-field paths.`,
    {
      errors: parsed.error.issues,
    },
  );
}

/**
 * Only trust the pre-transaction Google Places resolution if the
 * locked draft still has the same (normalized, lowercase) venue_name
 * we resolved against. Otherwise the user edited venue_name between
 * the snapshot read and the lock — fall back to "no resolution",
 * i.e. keep the submitted city.
 *
 * Both sides run through `normalizeString` (HTML-entity decode +
 * whitespace collapse) so `Caf&eacute;` on the snapshot compares
 * equal to `Café` after `normalizeEventStrings` ran inside the lock.
 */
function resolveForLockedDraft(
  snapshot: DraftVenueSnapshot | null,
  resolution: Awaited<ReturnType<typeof resolveVenueCity>> | null,
  lockedVenueName: string,
): Awaited<ReturnType<typeof resolveVenueCity>> {
  const NONE = { resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" as const };
  if (!snapshot || !resolution) return NONE;
  const snapshotName = normalizeString(snapshot.venueName).toLowerCase();
  const lockedName = normalizeString(lockedVenueName).toLowerCase();
  if (snapshotName !== lockedName) return NONE;
  return resolution;
}

// ---------------------------------------------------------------------------
// Main entrypoint
// ---------------------------------------------------------------------------

interface TransactionState {
  draft: LockedDraft;
  data: EventDraftData;
  posterId: string;
  promotedKeys: readonly string[];
  possibleDuplicates: readonly SameStartEvent[];
}

export async function publishDraft(
  deps: PublishDeps,
  input: PublishInput,
): Promise<PublishResult> {
  const { sql, storage, options } = deps;

  // Ledger of destination-bucket keys successfully copied before commit.
  // Lives on the outer closure so we can roll them back if the
  // transaction later fails.
  const promotedKeys: string[] = [];
  let state: TransactionState | null = null;

  // Resolve the venue city OUTSIDE the transaction. `resolveVenueCity`
  // makes two external HTTP calls (autocomplete + details) with up to
  // 15s each — holding that under the `FOR UPDATE` row lock acquired by
  // `selectDraftForUpdate` can exhaust the connection pool and trip
  // `idle_in_transaction_session_timeout` under concurrent publishes.
  // Read the venue fields with a non-locking snapshot first, resolve,
  // then only apply the resolution inside the transaction if the draft's
  // venue_name hasn't changed in the meantime.
  const snapshot = await readDraftVenueSnapshot(sql, {
    draftId: input.draftId,
    userEmail: input.userEmail,
  });
  const snapshotResolution = snapshot
    ? await resolveVenueCity({
        venueName: snapshot.venueName,
        cityHint: snapshot.venueCity,
        countryCode: snapshot.venueCountry,
      })
    : null;

  try {
    state = (await sql.begin(
      async (conn): Promise<TransactionState> => {
        // 1. Acquire draft lock + read locked rows.
        const draft = await selectDraftForUpdate(conn, {
          draftId: input.draftId,
          userEmail: input.userEmail,
        });
        // Decode HTML entities + collapse whitespace on every free-text
        // field BEFORE dedupe runs. A draft saved with `"Drag &amp; Draw"`
        // must converge to the same dedupe candidate as a draft saved with
        // `"Drag & Draw"` — otherwise identical events bypass dedupe and
        // ship as separate rows.
        const normalized = normalizeEventStrings(validateEventData(draft.event_data));

        // Apply the pre-resolved venue city only if the snapshot was
        // against the same venue_name we're publishing. If the user
        // edited venue_name between snapshot and lock, fall back to the
        // submitted city — same fail-closed behavior as a resolver error.
        const resolution = resolveForLockedDraft(snapshot, snapshotResolution, normalized.venue_name);
        const submittedCityLower = (normalized.venue_city ?? "").trim().toLowerCase();
        const resolvedCityLower = (resolution.resolvedCity ?? "").trim().toLowerCase();
        const shouldOverride =
          resolution.confidence === "high" &&
          resolution.resolvedCity !== null &&
          resolvedCityLower !== submittedCityLower;
        const data = {
          ...normalized,
          venue_city: shouldOverride ? resolution.resolvedCity : normalized.venue_city,
          venue_country: normalized.venue_country ?? resolution.resolvedCountry,
        };
        const tags = normalizeTags(data.tags ?? []);

        // 2. Fetch primary media bytes (best-effort — tolerate backends
        // that can't serve bytes; hash falls back to storage_path).
        const primaryBytes = await readPrimaryMediaBytes(
          storage,
          options.draftsBucket,
          draft.primary_media_path,
        );
        const contentHash = computeContentHash({
          primaryBytes,
          storagePath: draft.primary_media_path,
        });

        // 3. Metadata-first dedupe on the same connection. Strong match
        // throws 409 — no writes happen.
        const userUrls = collectUserProvidedUrls(data);
        const candidate = buildDedupeCandidate(data, draft.user_email, userUrls);
        await lockPublishes(conn);
        const sameStart = await findSameStart(conn, {
          title: candidate.event_title,
          venue_name: candidate.venue_name,
          venue_city: candidate.venue_city,
          ticketing_url: candidate.ticketing_url,
          starts: (data.event_datetime_ranges ?? []).map((range) => range.start),
          stops: (data.event_datetime_ranges ?? []).flatMap((range) => range.stop ?? []),
        });
        const duplicate = sameStart.duplicate
          ? { poster_id: sameStart.duplicate.poster_id, similarity: 1 }
          : await findDuplicate(conn, candidate, options.dedupe);
        if (duplicate !== null) {
          // Fetch the existing event's URL on the same connection so the
          // 409 envelope can point callers at the live page without a
          // second round-trip. Null propagates to the envelope (field
          // omitted) rather than fabricating a malformed path.
          const eventUrl = await resolveExistingEventUrl(
            conn,
            duplicate.poster_id,
          );
          throw new PublishDuplicateError({
            posterId: duplicate.poster_id,
            similarity: duplicate.similarity,
            eventUrl,
            liveStarts: sameStart.liveStarts,
          });
        }

        // 4. Upsert poster row on `text_hash`.
        const posterId = await upsertPoster(conn, {
          draft,
          contentHash,
          userProvidedUrls: userUrls,
        });

        // 5. Copy draft objects → posters bucket, then INSERT/DELETE the
        // media rows. Copy happens while lock is held so we can roll the
        // destination-bucket objects back on later failure.
        const promote = await promoteDraftMediaObjects({
          storage,
          mediaRows: draft.media_rows,
          srcBucket: options.draftsBucket,
          dstBucket: options.postersBucket,
        });
        for (const key of promote.promotedKeys) promotedKeys.push(key);
        await reparentMediaRows(conn, { draft, posterId });

        // 6. INSERT event row + entities.
        await insertEvent(conn, { posterId, data, tags });
        await insertEntities(conn, { posterId, entities: data.entities ?? [] });

        // 7. UPDATE posters.search_blob.
        const blob = buildPublishSearchBlob({
          data,
          tags,
          ticketingUrl: data.ticketing_url ?? null,
        });
        await writePosterSearchBlob(conn, { posterId, blob });

        // 8. Delete the source draft row so listing/cleanup paths can't
        // race with the just-published event.
        await conn.unsafe(
          `DELETE FROM poster_drafts WHERE id = $1`,
          [draft.draft_id] as unknown as never[],
        );

        return {
          draft,
          data,
          posterId,
          promotedKeys: promote.promotedKeys,
          possibleDuplicates: sameStart.review,
        };
      },
    )) as TransactionState;
  } catch (err) {
    // Transaction rolled back. Destination-bucket objects we already
    // copied are now orphans — clean them up best-effort. If no keys
    // were promoted (e.g. duplicate 409, or copy ran as a no-op in
    // local dev), the helper short-circuits.
    if (promotedKeys.length > 0 && options.postersBucket) {
      await rollbackPromotedObjects({
        storage,
        bucket: options.postersBucket,
        keys: promotedKeys,
      });
    }
    throw err;
  }

  // Post-commit: best-effort cleanup of draft-bucket originals. Only
  // delete keys we actually promoted — optional derivatives that failed
  // to copy are still unique to the drafts bucket, and deleting them
  // here would permanently drop that width for the published poster.
  try {
    await cleanupPromotedDraftOriginals({
      storage,
      srcBucket: options.draftsBucket,
      dstBucket: options.postersBucket,
      keys: promotedKeys,
    });
  } catch (err) {
    // cleanup helper is itself best-effort — this catch is defensive.
    console.warn("[publish] post-commit cleanup raised:", err);
  }

  const eventUrl = buildEventUrl({
    posterId: state.posterId,
    title: state.data.title,
    venue_city: state.data.venue_city ?? null,
    // `EventDraftData` has no `venue_address`; pass `venue_name` as the
    // 2-part-location tie-breaker so `buildEventPath` runs the same
    // fallback as the SEO canonical builder (keeps publish response and
    // SEO canonical byte-equal for the same row).
    venue_address: null,
    venue_name: state.data.venue_name ?? null,
  });
  return {
    poster_id: state.posterId,
    event_url: eventUrl,
    is_duplicate: false,
    possible_duplicates: state.possibleDuplicates,
  };
}

// Keep helper exports that tests reach into.
export { rollbackPromotedObjects, iterMediaKeys };
