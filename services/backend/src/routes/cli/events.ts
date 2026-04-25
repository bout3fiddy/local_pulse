/**
 * `/api/cli/events/*` — CLI read surface ports.
 *
 *   GET /api/cli/events/search            (public, cursor pagination)
 *   GET /api/cli/events/{poster_id}       (public, sectioned detail)
 *   GET /api/cli/events/{poster_id}/editable  (CLI token, editable fields)
 *
 * Search + detail delegate to WP-05's `services/events/read-service.ts` —
 * the single source of truth for event reads. Compact-card projection,
 * query parsing, and editable-payload building live in the sibling
 * `events-search.ts` / `events-editable.ts` modules to keep this file
 * under the repo's ≤500 LOC guardrail.
 */

import type { Hono } from "hono";
import type { EventDetail } from "@localpulse/api-contracts";

import type { AppEnv } from "../../app/createApp";
import { getSettings } from "../../config/env";
import {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
  SEARCH_CACHE_CONTROL,
} from "../../db/queries/events-constants";
import { getPool } from "../../db/pool";
import { authOptional, authRequired } from "../../middleware/auth";
import { AuthErrorMessages } from "../../shared/error-messages";
import { codedError, simpleError } from "../../shared/error-responses";
import { getEventDetail } from "../../services/events/read-service";
import {
  buildEventPathFromDetail,
  toAbsoluteUrl,
} from "../../services/seo/url";
import {
  parseSearchQuery,
  runCliSearch,
} from "./events-search";
import {
  EDITABLE_POSTER_UUID_RE,
  EditableConflictError,
  EditableForbiddenError,
  EditableNotFoundError,
  getEditablePayload,
} from "./events-editable";

// ---------------------------------------------------------------------------
// Cache-control helper. Constants are sourced from
// `@localpulse/api-contracts` (via the events-constants re-export) so
// WP-06 eliminated the local duplicates that used to live here.
// ---------------------------------------------------------------------------

function detailCacheControl(): string {
  return `public, max-age=${EVENTS_CACHE_MAX_AGE_SECONDS}, stale-while-revalidate=${EVENTS_CACHE_SWR_SECONDS}`;
}

// ---------------------------------------------------------------------------
// Sectioned detail payload
// ---------------------------------------------------------------------------

const AVAILABLE_DETAIL_SECTIONS = [
  "event",
  "poster",
  "media",
  "links",
] as const;
type DetailSection = (typeof AVAILABLE_DETAIL_SECTIONS)[number];
const CLI_DETAIL_SECTIONS_MAX = AVAILABLE_DETAIL_SECTIONS.length;

function parseSections(raw: string | null): DetailSection[] {
  if (!raw || raw.length === 0) return [...AVAILABLE_DETAIL_SECTIONS];
  const parts = raw
    .split(",")
    .map((p) => p.trim())
    .filter((p) => p.length > 0);
  // Preserve caller-specified section order, de-duped. Unknown sections
  // are silently dropped — only known section keys are honored.
  const seen = new Set<DetailSection>();
  const out: DetailSection[] = [];
  for (const p of parts) {
    if ((AVAILABLE_DETAIL_SECTIONS as readonly string[]).includes(p)) {
      const s = p as DetailSection;
      if (!seen.has(s)) {
        seen.add(s);
        out.push(s);
      }
    }
  }
  return out;
}

interface CliDetailPayload {
  readonly poster_id: string;
  readonly frontend_url: string;
  readonly sections: Record<string, unknown>;
  readonly available_sections: readonly string[];
}

function buildDetailSections(
  detail: EventDetail,
  sections: readonly DetailSection[],
  frontendUrl: string,
): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const section of sections) {
    if (section === "event") {
      out.event = detail.event;
    } else if (section === "poster") {
      out.poster = {
        poster_id: detail.poster.poster_id,
        status: detail.poster.status ?? null,
        poster_url: detail.poster_url ?? null,
      };
    } else if (section === "media") {
      out.media = detail.poster_media ?? [];
    } else if (section === "links") {
      out.links = {
        frontend_url: frontendUrl,
        event_page_url:
          typeof detail.event.event_page_url === "string"
            ? detail.event.event_page_url
            : null,
      };
    }
  }
  return out;
}

// ---------------------------------------------------------------------------
// Route registration
// ---------------------------------------------------------------------------

export function registerCliEventRoutes(app: Hono<AppEnv>): void {
  app.get("/api/cli/events/search", authOptional(), async (c) => {
    const parsed = parseSearchQuery(new URL(c.req.url));
    const payload = await runCliSearch(parsed);
    return new Response(JSON.stringify(payload), {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": SEARCH_CACHE_CONTROL,
      },
    });
  });

  // Editable subpath registers before the static detail path so Hono's
  // matcher prefers the longer pattern.
  app.get(
    "/api/cli/events/:poster_id/editable",
    authRequired(),
    async (c) => {
      const posterId = c.req.param("poster_id");
      if (!EDITABLE_POSTER_UUID_RE.test(posterId)) {
        return c.json(
          simpleError(
            `Poster ID "${posterId}" is not a valid UUID — expected format: 8-4-4-4-12 hex chars (e.g. abc12345-...).`,
          ),
          400,
        );
      }
      const user = c.get("user");
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      try {
        const payload = await getEditablePayload(
          getPool(),
          posterId,
          user.email,
        );
        return c.json(payload, 200);
      } catch (err) {
        if (err instanceof EditableNotFoundError) {
          return c.json(codedError(err.message, "poster_not_found"), 404);
        }
        if (err instanceof EditableForbiddenError) {
          return c.json(
            codedError(err.message, "poster_owner_mismatch"),
            403,
          );
        }
        if (err instanceof EditableConflictError) {
          return c.json(
            codedError(err.message, "poster_not_editable_state"),
            409,
          );
        }
        console.error("CLI editable fetch failed:", err);
        return c.json(
          simpleError(
            `Could not load editable view for poster ${posterId} (DB read failed). Retry safe in 30s.`,
          ),
          500,
        );
      }
    },
  );

  app.get("/api/cli/events/:poster_id", authOptional(), async (c) => {
    const posterId = c.req.param("poster_id");
    const url = new URL(c.req.url);
    const sectionsRaw = url.searchParams.get("sections");
    if (sectionsRaw !== null && sectionsRaw.length > 200) {
      return c.json(simpleError("sections parameter too long"), 422);
    }
    const sections = parseSections(sectionsRaw);
    if (sections.length > CLI_DETAIL_SECTIONS_MAX) {
      return c.json(
        simpleError(
          `\`sections\` query param has too many values (max ${CLI_DETAIL_SECTIONS_MAX}). Pick a smaller subset of: ${AVAILABLE_DETAIL_SECTIONS.join(", ")}.`,
        ),
        400,
      );
    }

    const sql = getPool();
    const detail = await getEventDetail({
      sql,
      poster_id: posterId,
      owner_email: null,
      include_private: false,
    });
    if (!detail) {
      return c.json(
        codedError(
          `Poster ${posterId} not found in the events index — it may be deleted or unpublished.`,
          "poster_not_found",
        ),
        404,
      );
    }

    const siteUrl = getSettings().services.siteUrl;
    const frontendUrl = toAbsoluteUrl(
      buildEventPathFromDetail(detail),
      siteUrl,
    );
    const payload: CliDetailPayload = {
      poster_id: posterId,
      frontend_url: frontendUrl,
      sections: buildDetailSections(detail, sections, frontendUrl),
      available_sections: AVAILABLE_DETAIL_SECTIONS,
    };
    return new Response(JSON.stringify(payload), {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": detailCacheControl(),
      },
    });
  });
}
