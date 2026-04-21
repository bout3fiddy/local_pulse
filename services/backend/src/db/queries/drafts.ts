/**
 * Raw SQL for `/api/drafts/*` — CRUD only.
 *
 * Column order / CTE names / alias names are stable so query plans
 * remain efficient. Media-side queries live in `draft-media.ts`.
 */

import type { Sql, TransactionSql } from "postgres";

import { DRAFTS_PAGE_LIMIT } from "../../shared/status-constants";
import { derivativeKeysForStoragePath } from "../../services/drafts/media-preview";
import type {
  DraftRowBase,
  DraftRowWithPrimaryMedia,
} from "../../services/drafts/serializer";

type Conn = Sql | TransactionSql;

// The primary-media JOIN is a LATERAL subquery so we always pull the
// same "best" media row (primary > sort_order > created_at) regardless
// of how large the draft's media set grows.
const DRAFT_COLUMNS = `
    d.id, d.user_email, d.urls, d.ticket_url,
    d.location_hint, d.extra_context, d.status, d.error_message, d.metadata,
    d.event_data,
    d.created_at, d.updated_at,
    pm.storage_path AS primary_media_storage_path,
    pm.preview_path AS primary_media_preview_path,
    pm.media_type   AS primary_media_type
`;

const PRIMARY_MEDIA_JOIN = `
    LEFT JOIN LATERAL (
        SELECT m.storage_path, m.preview_path, m.media_type
        FROM poster_draft_media m
        WHERE m.draft_id = d.id
        ORDER BY m.is_primary DESC, m.sort_order ASC, m.created_at ASC
        LIMIT 1
    ) pm ON TRUE
`;

export async function listDraftsByUser(
  sql: Conn,
  userEmail: string,
  status?: string | null,
): Promise<DraftRowWithPrimaryMedia[]> {
  const params: unknown[] = [userEmail, DRAFTS_PAGE_LIMIT];
  let whereStatus = "";
  if (status) {
    whereStatus = " AND d.status = $3";
    params.push(status);
  }
  const rows = await sql.unsafe(
    `
      SELECT ${DRAFT_COLUMNS}
      FROM poster_drafts d
      ${PRIMARY_MEDIA_JOIN}
      WHERE LOWER(TRIM(d.user_email)) = LOWER(TRIM($1))
        ${whereStatus}
      ORDER BY d.updated_at DESC
      LIMIT $2
    `,
    params as unknown as never[],
  );
  return rows as unknown as DraftRowWithPrimaryMedia[];
}

export async function getDraftById(
  sql: Conn,
  draftId: string,
  userEmail: string,
): Promise<DraftRowWithPrimaryMedia | null> {
  const rows = (await sql.unsafe(
    `
      SELECT ${DRAFT_COLUMNS}
      FROM poster_drafts d
      ${PRIMARY_MEDIA_JOIN}
      WHERE d.id = $1
        AND LOWER(TRIM(d.user_email)) = LOWER(TRIM($2))
      LIMIT 1
    `,
    [draftId, userEmail] as unknown as never[],
  )) as unknown as DraftRowWithPrimaryMedia[];
  return rows[0] ?? null;
}

export interface CreateDraftInput {
  readonly userEmail: string;
  readonly urls: readonly string[];
  readonly ticketUrl: string | null;
  readonly locationHint: string | null;
  readonly extraContext: string | null;
  readonly status: string;
  readonly errorMessage: string | null;
  readonly metadata: Record<string, unknown> | null;
  readonly eventData: Record<string, unknown> | null;
  /** Optional SHA-256 hex of the primary poster bytes. Backs the partial
   * unique index that collapses active duplicate drafts (see Fix 5). */
  readonly primaryPosterSha256?: string | null;
}

export async function insertDraft(
  sql: Conn,
  input: CreateDraftInput,
): Promise<DraftRowBase | null> {
  const rows = (await sql.unsafe(
    `
      INSERT INTO poster_drafts (
          user_email, urls, ticket_url,
          location_hint, extra_context, status, error_message, metadata,
          event_data, primary_poster_sha256,
          created_at, updated_at
      )
      VALUES (
          $1, $2::jsonb, $3, $4, $5, $6, $7,
          COALESCE($8::jsonb, '{}'::jsonb),
          $9::jsonb, $10,
          NOW(), NOW()
      )
      RETURNING id, user_email, urls, ticket_url,
                location_hint, extra_context, status, error_message, metadata,
                event_data,
                created_at, updated_at
    `,
    [
      input.userEmail,
      JSON.stringify(input.urls ?? []),
      input.ticketUrl,
      input.locationHint,
      input.extraContext,
      input.status,
      input.errorMessage,
      input.metadata === null ? null : JSON.stringify(input.metadata),
      input.eventData === null ? null : JSON.stringify(input.eventData),
      input.primaryPosterSha256 ?? null,
    ] as unknown as never[],
  )) as unknown as DraftRowBase[];
  return rows[0] ?? null;
}

/**
 * Look up an active draft by (user, primary_poster_sha256) — the same
 * tuple backing the partial unique index. Used by POST /api/drafts to
 * route colliding requests to the existing draft instead of inserting a
 * new row.
 *
 * Returns `null` when no active draft exists for this sha. An inactive
 * draft (status='failed') does not collide; see the migration comment.
 */
export async function findActiveDraftByPosterSha(
  sql: Conn,
  userEmail: string,
  sha256: string,
): Promise<DraftRowBase | null> {
  const rows = (await sql.unsafe(
    `
      SELECT id, user_email, urls, ticket_url,
             location_hint, extra_context, status, error_message, metadata,
             event_data,
             created_at, updated_at
      FROM poster_drafts
      WHERE LOWER(TRIM(user_email)) = LOWER(TRIM($1))
        AND primary_poster_sha256 = $2
        AND status IN ('uploading', 'processing', 'ready')
      ORDER BY updated_at DESC
      LIMIT 1
    `,
    [userEmail, sha256] as unknown as never[],
  )) as unknown as DraftRowBase[];
  return rows[0] ?? null;
}

/**
 * Conditional UPDATE: callers pass a sparse `provided` set flagging
 * which columns are touched. The SQL uses `CASE WHEN provided THEN new
 * ELSE old END` so unprovided columns preserve their existing value
 * atomically.
 */
export interface UpdateDraftInput {
  readonly draftId: string;
  readonly userEmail: string;
  readonly urls?: readonly string[] | undefined;
  readonly ticketUrl?: string | null | undefined;
  readonly locationHint?: string | null | undefined;
  readonly extraContext?: string | null | undefined;
  readonly status?: string | undefined;
  readonly errorMessage?: string | null | undefined;
  readonly metadata?: Record<string, unknown> | null | undefined;
  readonly eventData?: Record<string, unknown> | null | undefined;
}

export async function updateDraft(
  sql: Conn,
  input: UpdateDraftInput,
): Promise<DraftRowBase | null> {
  const hasUrls = input.urls !== undefined;
  const hasTicket = input.ticketUrl !== undefined;
  const hasLocation = input.locationHint !== undefined;
  const hasExtra = input.extraContext !== undefined;
  const hasStatus = input.status !== undefined;
  const hasError = input.errorMessage !== undefined;
  const hasMetadata = input.metadata !== undefined;
  const hasEventData = input.eventData !== undefined;

  const params: unknown[] = [
    hasUrls,
    hasUrls ? JSON.stringify(input.urls ?? []) : null,
    hasTicket,
    input.ticketUrl ?? null,
    hasLocation,
    input.locationHint ?? null,
    hasExtra,
    input.extraContext ?? null,
    hasStatus,
    input.status ?? null,
    hasError,
    input.errorMessage ?? null,
    hasMetadata,
    input.metadata == null ? null : JSON.stringify(input.metadata),
    hasEventData,
    input.eventData == null ? null : JSON.stringify(input.eventData),
    input.draftId,
    input.userEmail,
  ];

  const rows = (await sql.unsafe(
    `
      UPDATE poster_drafts
      SET urls = CASE WHEN $1 THEN $2::jsonb ELSE urls END,
          ticket_url = CASE WHEN $3 THEN $4 ELSE ticket_url END,
          location_hint = CASE WHEN $5 THEN $6 ELSE location_hint END,
          extra_context = CASE WHEN $7 THEN $8 ELSE extra_context END,
          status = CASE WHEN $9 THEN $10 ELSE status END,
          error_message = CASE WHEN $11 THEN $12 ELSE error_message END,
          metadata = CASE WHEN $13 THEN $14::jsonb ELSE metadata END,
          event_data = CASE WHEN $15 THEN $16::jsonb ELSE event_data END,
          updated_at = NOW()
      WHERE id = $17
        AND LOWER(TRIM(user_email)) = LOWER(TRIM($18))
      RETURNING id, user_email, urls, ticket_url,
                location_hint, extra_context, status, error_message, metadata,
                event_data,
                created_at, updated_at
    `,
    params as unknown as never[],
  )) as unknown as DraftRowBase[];
  return rows[0] ?? null;
}

export interface DraftDeletionPlan {
  /** De-duplicated list of object paths to delete from the drafts bucket. */
  readonly mediaPaths: readonly string[];
  /** `metadata->>'poster_id'` if the deleted draft referenced an unpublished poster. */
  readonly unpublishedPosterId: string | null;
}

/**
 * Delete `poster_drafts` + cascade media rows; optionally tear down an
 * orphaned unpublished poster shell. Runs inside a transaction; the
 * caller issues best-effort storage deletes *after* commit.
 */
export async function deleteDraftInTransaction(
  sql: Sql,
  draftId: string,
  userEmail: string,
): Promise<DraftDeletionPlan | null> {
  return (await sql.begin(async (tx) => {
    const mediaRows = (await tx.unsafe(
      `
        SELECT m.storage_path, m.preview_path, m.media_type
        FROM poster_draft_media m
        JOIN poster_drafts d ON d.id = m.draft_id
        WHERE m.draft_id = $1
          AND LOWER(TRIM(d.user_email)) = LOWER(TRIM($2))
        ORDER BY m.created_at ASC
      `,
      [draftId, userEmail] as unknown as never[],
    )) as unknown as {
      storage_path: string | null;
      preview_path: string | null;
      media_type: string | null;
    }[];

    // Cascade-delete any media rows so the draft FK can be released in
    // the same transaction. Postgres is happy to batch this either way,
    // but an explicit DELETE keeps the intent visible in the log.
    await tx.unsafe(
      `DELETE FROM poster_draft_media WHERE draft_id = $1`,
      [draftId] as unknown as never[],
    );

    const draftRows = (await tx.unsafe(
      `
        DELETE FROM poster_drafts
        WHERE id = $1
          AND LOWER(TRIM(user_email)) = LOWER(TRIM($2))
        RETURNING metadata
      `,
      [draftId, userEmail] as unknown as never[],
    )) as unknown as { metadata: unknown }[];

    if (draftRows.length === 0) return null;

    // Check if metadata referenced an unpublished poster shell. Only
    // tear it down when it is still unpublished (published posters are
    // immutable from the draft path).
    let unpublishedPosterId: string | null = null;
    const metadata = draftRows[0]?.metadata;
    const posterId = extractPosterIdFromMetadata(metadata);
    if (posterId) {
      const posterRows = (await tx.unsafe(
        `SELECT published FROM posters
         WHERE poster_id = $1
           AND LOWER(TRIM(uploaded_by)) = LOWER(TRIM($2))`,
        [posterId, userEmail] as unknown as never[],
      )) as unknown as { published: boolean | null }[];
      if (posterRows[0] && !posterRows[0].published) {
        await tx.unsafe(
          `DELETE FROM posters
           WHERE poster_id = $1
             AND LOWER(TRIM(uploaded_by)) = LOWER(TRIM($2))`,
          [posterId, userEmail] as unknown as never[],
        );
        unpublishedPosterId = posterId;
      }
    }

    const paths = new Set<string>();
    for (const row of mediaRows) {
      if (row.storage_path) {
        paths.add(row.storage_path);
        // Image uploads ship responsive WebP derivatives (see the upload
        // path in routes/drafts/media.ts). Without this, a whole-draft
        // delete would orphan them in the drafts bucket. Default null
        // `media_type` to "image" so this stays aligned with the publish
        // path (`iterMediaKeys`), which uses the same `?? "image"` default.
        if ((row.media_type ?? "image") === "image") {
          for (const key of derivativeKeysForStoragePath(row.storage_path)) {
            paths.add(key);
          }
        }
      }
      if (row.preview_path) paths.add(row.preview_path);
    }
    return {
      mediaPaths: Array.from(paths).sort(),
      unpublishedPosterId,
    } satisfies DraftDeletionPlan;
  })) as DraftDeletionPlan | null;
}

function extractPosterIdFromMetadata(raw: unknown): string | null {
  let parsed: unknown = raw;
  if (typeof raw === "string") {
    try {
      parsed = JSON.parse(raw);
    } catch {
      return null;
    }
  }
  if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
    const value = (parsed as Record<string, unknown>).poster_id;
    return typeof value === "string" && value.length > 0 ? value : null;
  }
  return null;
}

// Note: retry is implemented as an alias for publish —
// `routes/drafts/lifecycle.ts` calls `publishDraft` directly and never
// touches poster_drafts.status here.
