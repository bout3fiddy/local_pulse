/**
 * Ownership endpoints + shared middleware.
 *
 * Ports:
 *   - `GET /api/my-posters`            — list owner's published posters
 *   - `GET /api/poster/{id}/can-edit`  — `{ can_edit, reason }`
 *   - `GET /api/poster/{id}/status`    — enrichment status (polled by UI)
 *
 * Also exports `requirePosterOwner(c, posterId, userEmail)` — the 403
 * gate used by every other edit route. Returning the Python error body
 * unchanged keeps frontend error-toast parity.
 */

import type { Context, Hono } from "hono";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";
import {
  fetchPosterStatus,
  fetchUserPosters,
  type UserPosterRow,
} from "../../db/queries/edit";
import { authRequired } from "../../middleware/auth";
import { buildPosterUrl } from "../../services/events/poster-url";
import { htmlUnescape } from "../../services/events/html-unescape";
import {
  fetchPosterMetadata,
  OWNERSHIP_ERROR_MESSAGE,
  PUBLISHED_POSTER_STATUSES,
  verifyPosterOwnership,
  type PosterMetadataRow,
} from "../../services/edit/ownership";
import { parseSearchBlob } from "../../services/edit/search-blob-adapter";
import { simpleError } from "../../shared/error-responses";

// ---------------------------------------------------------------------------
// Shared: ownership 403 gate
// ---------------------------------------------------------------------------

export type RequirePosterOwnerResult =
  | { readonly ok: true; readonly row: PosterMetadataRow }
  | { readonly ok: false; readonly response: Response };

/**
 * 403-gated lookup of the poster metadata row. Returns the row on
 * success so callers don't re-run the same SELECT. The helper is
 * email-compared case-insensitively; matches Python parity.
 */
export async function requirePosterOwner(
  c: Context<AppEnv>,
  posterId: string,
  userEmail: string,
): Promise<RequirePosterOwnerResult> {
  const sql = getPool();
  const row = await fetchPosterMetadata(sql, posterId);
  const normalizedOwner = (row?.uploaded_by ?? "").trim().toLowerCase();
  const normalizedCaller = userEmail.trim().toLowerCase();
  if (!row || !normalizedOwner || normalizedOwner !== normalizedCaller) {
    return {
      ok: false,
      response: c.json(simpleError(OWNERSHIP_ERROR_MESSAGE), 403),
    };
  }
  return { ok: true, row };
}

// ---------------------------------------------------------------------------
// Serializers
// ---------------------------------------------------------------------------

interface UserPosterSummary {
  poster_id: string;
  poster_url: string | null;
  title: string | null;
  venue_name: string | null;
  venue_city: string | null;
  event_date: string | null;
  status: string;
  published: boolean;
  created_at: string | null;
}

function extractEventDate(
  blob: Record<string, unknown> | null,
): string | null {
  if (!blob) return null;
  const scalar = blob.event_datetime;
  if (typeof scalar === "string" && scalar) return scalar;
  const list = blob.event_datetimes;
  if (Array.isArray(list)) {
    for (const v of list) {
      if (typeof v === "string" && v) return v;
    }
  }
  return null;
}

function toIsoOrNull(value: Date | string | null | undefined): string | null {
  if (!value) return null;
  if (value instanceof Date) {
    return Number.isFinite(value.getTime()) ? value.toISOString() : null;
  }
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toISOString();
}

function buildPosterSummary(row: UserPosterRow): UserPosterSummary {
  const blob = parseSearchBlob(row.search_blob);
  const title =
    blob && typeof blob.title === "string" ? htmlUnescape(blob.title) : null;
  const venueName =
    blob && typeof blob.venue_name === "string"
      ? htmlUnescape(blob.venue_name)
      : null;
  const venueCity =
    blob && typeof blob.venue_city === "string"
      ? htmlUnescape(blob.venue_city)
      : null;

  return {
    poster_id: String(row.poster_id),
    poster_url: row.file_path ? buildPosterUrl(row.file_path) : null,
    title,
    venue_name: venueName,
    venue_city: venueCity,
    event_date: extractEventDate(blob),
    status: row.status,
    published: row.published ?? true,
    created_at: toIsoOrNull(row.created_at),
  };
}

// ---------------------------------------------------------------------------
// Routes
// ---------------------------------------------------------------------------

export function registerOwnershipRoutes(app: Hono<AppEnv>): void {
  // GET /api/my-posters
  app.get("/api/my-posters", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError("Not authenticated"), 401);

    try {
      const sql = getPool();
      const rows = await fetchUserPosters(
        sql,
        user.email,
        [...PUBLISHED_POSTER_STATUSES],
      );
      return c.json(rows.map(buildPosterSummary));
    } catch (err) {
      console.error("Failed to fetch user posters", err);
      return c.json(simpleError("Failed to fetch posters"), 500);
    }
  });

  // GET /api/poster/:posterId/can-edit
  app.get("/api/poster/:posterId/can-edit", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError("Not authenticated"), 401);
    const posterId = c.req.param("posterId");

    try {
      const sql = getPool();
      const canEdit = await verifyPosterOwnership(sql, posterId, user.email);
      return c.json(
        canEdit
          ? { can_edit: true, reason: "User owns this poster" }
          : { can_edit: false, reason: "User does not own this poster" },
      );
    } catch (err) {
      console.error("Error checking edit permission", err);
      return c.json(simpleError("Failed to check edit permission"), 500);
    }
  });

  // GET /api/poster/:posterId/status
  app.get("/api/poster/:posterId/status", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError("Not authenticated"), 401);
    const posterId = c.req.param("posterId");

    if (!isValidUuid(posterId)) {
      return c.json(simpleError("Invalid poster ID format"), 400);
    }

    try {
      const sql = getPool();
      const row = await fetchPosterStatus(sql, posterId);
      if (!row) return c.json(simpleError("Poster not found"), 404);
      if ((row.uploaded_by ?? "") !== user.email) {
        return c.json(simpleError("Not authorized to view this poster"), 403);
      }

      const isRejected = row.is_safe === false;
      return c.json({
        poster_id: posterId,
        status: row.status,
        is_ready: row.status === "enriched" || row.status === "compiled",
        is_processing: row.status === "pending_enrichment",
        is_rejected: isRejected,
        rejection_reason: isRejected ? row.rejection_reason : null,
        is_failed: row.status === "failed",
        failed_reason: row.status === "failed" ? row.failed_reason : null,
        title: row.title,
        published: row.published ?? true,
      });
    } catch (err) {
      console.error("Error fetching poster status", err);
      return c.json(simpleError("Failed to fetch poster status"), 500);
    }
  });
}

import { isUuid as isValidUuid } from "../../shared/uuid";
export { isValidUuid };
