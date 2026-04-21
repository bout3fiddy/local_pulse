/**
 * EventDraftData — the canonical event JSON shape submitted to
 * `POST /api/drafts/{id}` (autosave) and `POST /api/drafts/{id}/publish`.
 *
 * Validators:
 *   - `DateRange` rejects `stop < start`.
 *   - Description paragraphs: strip, drop empties, enforce per-paragraph cap.
 *   - Performers: trim, drop empties, case-insensitive dedupe.
 *   - `event_type`: trim + lowercase, `""` → null.
 *   - Top-level `.strict()` ensures unknown fields are rejected.
 */
import { z } from "zod";

import {
  embedUrlShapeRemedy,
  isKnownEmbedLinkType,
  validateEmbedUrlShape,
  type KnownEmbedPlatform,
} from "./embed-url-shapes";

// --- Limits -----------------------------------------------------------------
export const MAX_TITLE_LENGTH = 200;
export const MAX_VENUE_NAME_LENGTH = 200;
export const MAX_VENUE_CITY_LENGTH = 100;
export const MAX_DESCRIPTION_LENGTH = 1000;
export const MAX_DESCRIPTION_PARAGRAPH_LENGTH = 4000;
export const MAX_DESCRIPTION_PARAGRAPH_COUNT = 10;
export const MAX_PERFORMERS_COUNT = 50;
export const MAX_PERFORMER_LENGTH = 200;
export const MAX_LINEUP_TEXT_LENGTH = 2000;
export const MAX_EVENT_TYPE_LENGTH = 64;
export const MAX_TICKETING_URL_LENGTH = 2000;
export const MAX_DATETIME_RANGES = 50;
export const MAX_EMBED_URLS = 3;
export const MAX_EMBED_URL_LENGTH = 2000;
export const MAX_ENTITIES_COUNT = 30;
export const MAX_ENTITY_NAME_LENGTH = 300;
export const MAX_ENTITY_DESCRIPTION_LENGTH = 2000;
export const MAX_ENTITY_ROLE_LENGTH = 200;
export const MAX_ENTITY_LINKS = 10;
export const MAX_ENTITY_LINK_TYPE_LENGTH = 64;
export const MAX_ENTITY_LINK_URL_LENGTH = 2000;
export const MAX_TAGS = 128; // raw input cap; normalizer caps the output
export const EMBED_PLATFORMS = ["spotify", "soundcloud", "youtube"] as const;

export type EmbedPlatform = (typeof EMBED_PLATFORMS)[number];

// --- DateRange --------------------------------------------------------------
// NOTE: Accepts any ISO-8601 datetime (with or without offset) so historical
// drafts that lack offsets continue to validate; the stricter
// `DateTimeAmsterdam` is used on outbound event responses where we control
// the emission.

// Parse an ISO datetime as epoch millis, treating naive (offset-free)
// inputs as UTC. `Date.parse("2026-05-01T12:00:00")` would otherwise
// use the host's local timezone, which makes validation depend on where
// the code runs (backend vs CLI vs browser) and allows the same payload
// to pass on one side and fail on the other.
const ISO_OFFSET_RE = /(?:Z|[+-]\d{2}:?\d{2})$/;
function parseIsoAsUtcMillis(raw: string): number {
  const normalized = ISO_OFFSET_RE.test(raw) ? raw : `${raw}Z`;
  return Date.parse(normalized);
}

export const DateRangeSchema = z
  .object({
    start: z.string().datetime({ offset: true, local: true }),
    stop: z.string().datetime({ offset: true, local: true }).nullable().optional(),
  })
  .strict()
  .superRefine((value, ctx) => {
    if (value.stop == null) return;
    // Compare as epoch millis. Treat naive values as UTC so the
    // comparison is deterministic across environments (a mixed-form
    // payload that compared OK on the backend could otherwise fail in
    // the CLI or browser).
    const start = parseIsoAsUtcMillis(value.start);
    const stop = parseIsoAsUtcMillis(value.stop);
    if (Number.isFinite(start) && Number.isFinite(stop) && stop < start) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["stop"],
        message: "stop must not be earlier than start",
      });
    }
  });

export type DateRange = z.infer<typeof DateRangeSchema>;

// --- Pricing ----------------------------------------------------------------
// `free` is optional on the wire (backend defaults to false when absent).
export const DraftPricingSchema = z
  .object({
    free: z.boolean().optional(),
    amount: z.number().min(0).nullable().optional(),
    currency: z.string().max(8).nullable().optional(),
  })
  .strict();

export type DraftPricing = z.infer<typeof DraftPricingSchema>;

// --- EmbedUrl ---------------------------------------------------------------
// Shape-check the URL against the canonical pattern for its platform.
// Rejects search URLs, wrong hosts, wrong paths, and bad ID formats —
// catches most Haiku-fabricated embeds at schema-validation time.
// (Liveness checking — "does the resource actually exist?" — is a
// separate audit layer; see CLI `auditEmbedUrlLiveness`.)
export const EmbedUrlSchema = z
  .object({
    url: z.string().min(1).max(MAX_EMBED_URL_LENGTH),
    platform: z.enum(EMBED_PLATFORMS),
  })
  .strict()
  .superRefine((value, ctx) => {
    // Trim before shape-checking: normalization (which also trims) runs
    // post-parse, so a trimmable URL should not be rejected at the schema
    // boundary. Invalid-shape errors still fire for genuine mismatches
    // (wrong host, bad ID length, `/search/` URL).
    const result = validateEmbedUrlShape(value.url.trim(), value.platform as KnownEmbedPlatform);
    if (!result.ok) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["url"],
        message: embedUrlShapeRemedy(value.platform as KnownEmbedPlatform, result.reason),
        params: { shape_failure: result.reason },
      });
    }
  });

export type EmbedUrl = z.infer<typeof EmbedUrlSchema>;

// --- EntityLink -------------------------------------------------------------
// Plain `{type, url}` shape. The backend strips whitespace on the server side;
// the wire contract itself is `{type: string, url: string}`.
//
// When `type` matches a known embed platform (spotify/youtube/soundcloud/
// bandcamp/instagram), the URL must be a canonical resource URL. Unknown
// `type` values (website, tickets, etc.) stay free-form — the repo's strict
// rule against hardcoded classifications applies to content, not to media
// platforms where the embed renderer has a fixed contract.
export const EntityLinkSchema = z
  .object({
    type: z.string().min(1).max(MAX_ENTITY_LINK_TYPE_LENGTH),
    url: z.string().min(1).max(MAX_ENTITY_LINK_URL_LENGTH),
  })
  .strict()
  .superRefine((value, ctx) => {
    if (!isKnownEmbedLinkType(value.type)) return;
    const platform = value.type.trim().toLowerCase() as KnownEmbedPlatform;
    // Trim before shape-checking — see EmbedUrlSchema comment.
    const result = validateEmbedUrlShape(value.url.trim(), platform);
    if (!result.ok) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["url"],
        message: embedUrlShapeRemedy(platform, result.reason),
        params: { shape_failure: result.reason },
      });
    }
  });

export type EntityLink = z.infer<typeof EntityLinkSchema>;

// --- EntityDraft ------------------------------------------------------------
export const EntityDraftSchema = z
  .object({
    name: z.string().min(1).max(MAX_ENTITY_NAME_LENGTH),
    entity_type: z.string().min(1).max(100),
    description: z.string().max(MAX_ENTITY_DESCRIPTION_LENGTH).nullable().optional(),
    event_role: z.string().max(MAX_ENTITY_ROLE_LENGTH).nullable().optional(),
    // Nullable/optional so legacy payloads that omit `links` still validate.
    links: z.array(EntityLinkSchema).max(MAX_ENTITY_LINKS).nullable().optional(),
  })
  .strict();

export type EntityDraft = z.infer<typeof EntityDraftSchema>;
/** Alias used by the frontend publish components (EntityRow etc). */
export type EventEntityDraft = EntityDraft;

// --- Top-level EventDraftData ----------------------------------------------
// Length/count constraints are enforced here; the trim + normalize + dedupe
// transforms live on `normalizeEventDraftData()` below (run by the CLI
// `drafts create` flow and by the backend on publish). Keeping the schema
// transform-free keeps the inferred TS type straightforward.
export const EventDraftDataSchema = z
  .object({
    title: z.string().min(1).max(MAX_TITLE_LENGTH),
    event_datetime_ranges: z.array(DateRangeSchema).max(MAX_DATETIME_RANGES).default([]),
    venue_name: z.string().min(1).max(MAX_VENUE_NAME_LENGTH),
    venue_city: z.string().max(MAX_VENUE_CITY_LENGTH).nullable().optional(),
    event_type: z.string().max(MAX_EVENT_TYPE_LENGTH).nullable().optional(),
    tags: z.array(z.string()).max(MAX_TAGS).default([]),
    description: z.string().max(MAX_DESCRIPTION_LENGTH).nullable().optional(),
    description_paragraphs: z
      .array(z.string().max(MAX_DESCRIPTION_PARAGRAPH_LENGTH))
      .max(MAX_DESCRIPTION_PARAGRAPH_COUNT)
      .default([]),
    performers: z
      .array(z.string().max(MAX_PERFORMER_LENGTH))
      .max(MAX_PERFORMERS_COUNT)
      .default([]),
    lineup_text: z.string().max(MAX_LINEUP_TEXT_LENGTH).nullable().optional(),
    pricing: DraftPricingSchema.nullable().optional(),
    embed_urls: z.array(EmbedUrlSchema).max(MAX_EMBED_URLS).default([]),
    ticketing_url: z.string().max(MAX_TICKETING_URL_LENGTH).nullable().optional(),
    entities: z.array(EntityDraftSchema).max(MAX_ENTITIES_COUNT).default([]),
    is_cancelled: z.boolean().default(false),
    is_sold_out: z.boolean().default(false),
    is_postponed: z.boolean().default(false),
    /**
     * Declares whether this event has musicians on the bill. Drives the
     * severity of audit checks that are music-specific
     * (`embed_urls`, `entities` lineup) — Haiku agents ingesting markets,
     * storytelling, drag workshops, and similar non-music events need a
     * way to pass audit without fabricating Spotify URLs (Fix 6 in the
     * data-integrity plan).
     *
     * Defaults to `true` so existing callers keep working without change.
     * Pass `false` explicitly for non-music events.
     */
    is_music_event: z.boolean().default(true),
  })
  .strict();

export type EventDraftData = z.infer<typeof EventDraftDataSchema>;

/**
 * Trim an entity's scalar fields and filter empty links. Null-coerce empty
 * `event_role` and `description`. If `links[]` ends up empty, return `null`.
 *
 * Mirrors the webapp's `buildEntityDraft()`
 * (`services/public-runtime/src/components/publish/entityHelpers.ts`) so that
 * the normalized shape is identical regardless of ingestion path (webapp,
 * CLI drafts PATCH, CLI edit bulk-replace).
 */
export function normalizeEntity(input: EntityDraft): EntityDraft {
  const links = (input.links ?? [])
    .map((l) => ({ type: l.type.trim(), url: l.url.trim() }))
    .filter((l) => l.type && l.url);
  const description = input.description?.trim();
  const eventRole = input.event_role?.trim();
  return {
    name: input.name.trim(),
    entity_type: input.entity_type.trim(),
    description: description ? description : null,
    event_role: eventRole ? eventRole : null,
    links: links.length > 0 ? links : null,
  };
}

/** Apply {@link normalizeEntity} to every item in the array. */
export function normalizeEntities(input: EntityDraft[]): EntityDraft[] {
  return input.map(normalizeEntity);
}

/**
 * Apply server-side normalizers:
 *   - event_type → trim + lowercase, `""` → null
 *   - description_paragraphs → trim + drop empties
 *   - performers → trim + drop empties + case-insensitive dedupe
 *   - entities → see {@link normalizeEntity}
 *
 * Call this before persisting/publishing to keep the wire contract
 * symmetric with the backend behaviour.
 */
export function normalizeEventDraftData(input: EventDraftData): EventDraftData {
  const eventType = (() => {
    if (input.event_type == null) return input.event_type ?? null;
    const stripped = input.event_type.trim().toLowerCase();
    return stripped.length > 0 ? stripped : null;
  })();

  const paragraphs = (input.description_paragraphs ?? [])
    .map((p) => p.trim())
    .filter((p) => p.length > 0);

  const performers: string[] = [];
  const seen = new Set<string>();
  for (const raw of input.performers ?? []) {
    const stripped = raw.trim();
    if (!stripped) continue;
    const key = stripped.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    performers.push(stripped);
  }

  return {
    ...input,
    event_type: eventType,
    description_paragraphs: paragraphs,
    performers,
    entities: normalizeEntities(input.entities ?? []),
  };
}

/** Safe empty default — matches `packages/lp-cli/src/lib/event-draft-data.ts`. */
export function emptyEventDraftData(): EventDraftData {
  return {
    title: "",
    event_datetime_ranges: [],
    venue_name: "",
    venue_city: null,
    event_type: null,
    tags: [],
    description: null,
    description_paragraphs: [],
    performers: [],
    lineup_text: null,
    pricing: null,
    embed_urls: [],
    ticketing_url: null,
    entities: [],
    is_cancelled: false,
    is_sold_out: false,
    is_postponed: false,
    is_music_event: true,
  };
}

/** Detect embed platform from a URL — parity with the frontend helper. */
export function detectEmbedPlatform(url: string): EmbedPlatform | null {
  const trimmed = url.trim().toLowerCase();
  if (!trimmed) return null;
  if (trimmed.includes("open.spotify.com") || trimmed.includes("spotify.com")) return "spotify";
  if (trimmed.includes("soundcloud.com")) return "soundcloud";
  if (
    trimmed.includes("youtube.com") ||
    trimmed.includes("youtu.be") ||
    trimmed.includes("music.youtube.com")
  ) {
    return "youtube";
  }
  return null;
}
