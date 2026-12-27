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
  EMBED_PLATFORMS,
  embedUrlShapeRemedyFor,
  validateAsEventEmbed,
} from "../embeds/registry";
import { CountryCodeSchema, EVENT_FIELD_LIMITS } from "../events/field-registry";
import { DateTimeAmsterdam, parseAmsterdamDateTime } from "../shared/datetime";
import { PricingSchema, PricingSummarySchema } from "../shared/pricing";

// --- Limits -----------------------------------------------------------------
// PATCH-shared caps live on `EVENT_FIELD_LIMITS`; draft-only caps (counts,
// entity sub-limits) stay here.
export const {
  MAX_TITLE_LENGTH,
  MAX_VENUE_NAME_LENGTH,
  MAX_VENUE_CITY_LENGTH,
  MAX_DESCRIPTION_LENGTH,
  MAX_PERFORMER_LENGTH,
  MAX_PERFORMERS_COUNT,
  MAX_LINEUP_TEXT_LENGTH,
  MAX_EVENT_TYPE_LENGTH,
  MAX_TICKETING_URL_LENGTH,
} = EVENT_FIELD_LIMITS;

export const MAX_DESCRIPTION_PARAGRAPH_LENGTH = 4000;
export const MAX_DESCRIPTION_PARAGRAPH_COUNT = 10;
export const MAX_DATETIME_RANGES = 50;
export const MAX_RUN_EXCEPTIONS = 100;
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

// --- DateRange --------------------------------------------------------------
// Write-side date range. Both `start` and `stop` must satisfy
// `DateTimeAmsterdam` (ISO-8601 with an explicit `+HH:MM` offset; `Z` and
// naive strings are rejected). This is the single strict writer schema
// for event datetimes — read-side tolerance for historical rows lives in
// `EventDateTimeRead` (`libs/api-contracts/src/shared/datetime.ts`).

export const DateRangeSchema = z
  .object({
    start: DateTimeAmsterdam,
    stop: DateTimeAmsterdam.nullable().optional(),
    // With `weekdays` the range is a run; see `shared/date-runs.ts`.
    weekdays: z.array(z.number().int().min(1).max(7)).min(1).max(7).nullable().optional(),
    except: z
      .array(z.string().regex(/^\d{4}-\d{2}-\d{2}$/))
      .max(MAX_RUN_EXCEPTIONS)
      .nullable()
      .optional(),
  })
  .strict()
  .superRefine((value, ctx) => {
    if (value.stop == null) {
      if (value.weekdays != null || value.except != null) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["stop"],
          message: "a range with weekdays or except needs a stop",
        });
      }
      return;
    }
    const start = parseAmsterdamDateTime(value.start);
    const stop = parseAmsterdamDateTime(value.stop);
    if (start != null && stop != null && stop < start) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["stop"],
        message: "stop must not be earlier than start",
      });
    }
  });

export type DateRange = z.infer<typeof DateRangeSchema>;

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
    //
    // Event-level embeds use the stricter `validateAsEventEmbed` so Bandcamp
    // share URLs fail here with a distinct `share_url_not_embeddable` reason;
    // entity-link URLs keep the permissive canonical validator below.
    const result = validateAsEventEmbed(value.url.trim(), value.platform);
    if (!result.ok) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["url"],
        message: embedUrlShapeRemedyFor(value.platform, result.reason, "event_embed"),
        params: { shape_failure: result.reason },
      });
    }
  });

export type EmbedUrl = z.infer<typeof EmbedUrlSchema>;

// --- EntityLink -------------------------------------------------------------
// Plain `{type, url}` shape. The backend strips whitespace on the server side;
// the wire contract itself is `{type: string, url: string}`.
//
// Entity links are human-facing landing pages, not embed-renderer
// surfaces. Validate only the structural URL shape; per-platform
// pattern checks belong on `EmbedUrlSchema` (which DOES feed the
// embed renderer). Bandcamp artist pages and Spotify share URLs are
// valid landing targets but aren't directly embeddable.
export const EntityLinkSchema = z
  .object({
    type: z.string().min(1).max(MAX_ENTITY_LINK_TYPE_LENGTH),
    url: z.string().min(1).max(MAX_ENTITY_LINK_URL_LENGTH),
  })
  .strict()
  .superRefine((value, ctx) => {
    const trimmed = value.url.trim();
    let parsed: URL;
    try {
      parsed = new URL(trimmed);
    } catch {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["url"],
        message: "Entity link URL must be a parseable absolute URL.",
      });
      return;
    }
    if (parsed.protocol !== "https:") {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["url"],
        message: `Entity link URL must use https:// (got ${parsed.protocol}//).`,
      });
      return;
    }
    if (!parsed.hostname) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["url"],
        message: "Entity link URL must have a host.",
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
//
// `EventDraftDataObjectSchema` is the underlying ZodObject. The exported
// `EventDraftDataSchema` wraps it in `.superRefine` for cross-field
// contradiction checks; downstream callers that need shape introspection
// (`.shape`, `.keyof`) reach into `EVENT_DRAFT_DATA_FIELDS` instead.
export const EventDraftDataObjectSchema = z
  .object({
    title: z.string().min(1).max(MAX_TITLE_LENGTH),
    event_datetime_ranges: z.array(DateRangeSchema).max(MAX_DATETIME_RANGES).default([]),
    venue_name: z.string().min(1).max(MAX_VENUE_NAME_LENGTH),
    venue_city: z.string().max(MAX_VENUE_CITY_LENGTH).nullable().optional(),
    /** Looked up from the venue at publish time when left out. */
    venue_country: CountryCodeSchema.nullable().optional(),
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
    pricing: PricingSchema.nullable().optional(),
    embed_urls: z.array(EmbedUrlSchema).max(MAX_EMBED_URLS).default([]),
    ticketing_url: z.string().max(MAX_TICKETING_URL_LENGTH).nullable().optional(),
    entities: z.array(EntityDraftSchema).max(MAX_ENTITIES_COUNT).default([]),
    is_cancelled: z.boolean().default(false),
    is_sold_out: z.boolean().default(false),
    is_postponed: z.boolean().default(false),
    /**
     * The source gives a date but no start time. `start` then carries 12:00
     * only to hold the day; readers get the date alone, never that hour.
     */
    start_time_unknown: z.boolean().default(false),
    /**
     * Declares whether this event has musicians on the bill. Drives the
     * severity of audit checks that are music-specific (`embed_urls`,
     * `entities` lineup, performer/embed coverage).
     *
     * Defaults to `false`. Music is the stricter class, so strictness is
     * opt-in: an author who knows the event has musicians on the bill
     * asserts `is_music_event: true`, which engages the music-specific
     * audit gates. Authors of non-music events (markets, storytelling,
     * drag workshops, etc.) can simply omit the field and pass the
     * lighter audit. There is no per-invocation override flag — the
     * declaration lives on the draft so a reviewer sees it.
     */
    is_music_event: z.boolean().default(false),
  })
  .strict();

/**
 * Field names of the top-level event-draft shape, in declaration order.
 * Use this instead of `EventDraftDataSchema.shape` — the exported schema
 * is wrapped in `.superRefine` (a `ZodEffects`) and no longer carries
 * `.shape`. Single source of truth for "is this a known root field?".
 */
export const EVENT_DRAFT_DATA_FIELDS = Object.keys(
  EventDraftDataObjectSchema.shape,
) as Array<keyof typeof EventDraftDataObjectSchema.shape>;

export const EventDraftDataSchema = EventDraftDataObjectSchema
  .superRefine((value, ctx) => {
    if (value.is_cancelled && value.is_sold_out) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["is_sold_out"],
        message:
          "An event cannot be both cancelled and sold out — sold-out describes a live event that has no remaining tickets; a cancelled event has no tickets at all. Keep exactly one of `is_cancelled` or `is_sold_out`.",
      });
    }
    if (value.is_cancelled && value.is_postponed) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["is_postponed"],
        message:
          "An event cannot be both cancelled and postponed — postponed means rescheduled to a future date; cancelled means not happening at all. If the venue cancelled the original date and announced a new one, set `is_postponed: true` and update `event_datetime_ranges[].start` to the new date.",
      });
    }
    if (value.start_time_unknown && !value.ticketing_url?.trim()) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["ticketing_url"],
        message:
          "`start_time_unknown: true` needs a `ticketing_url` (the event or ticket page), so readers can look up the time themselves.",
      });
    }
  });

export type EventDraftData = z.infer<typeof EventDraftDataSchema>;

/**
 * Read-side counterpart to `EventDraftDataSchema`. The strict schema
 * (with cross-field refinements like `is_cancelled && is_sold_out` and
 * the `PricingSchema` `free && amount > 0` guard) is the contract for
 * INPUT validation — `validateEventDraftData`, the PATCH body, the
 * publish-time gate. Applying it on reads (`DraftSchema.event_data`,
 * `fetchDraft`, `fetchDrafts`) would brick `drafts list` / `drafts
 * edit` / cleanup flows for any historical row that was persisted
 * before the refinements existed.
 *
 * The read shape drops the `superRefine` and swaps the strict
 * `PricingSchema` for the tolerant `PricingSummarySchema` so legacy
 * jsonb deserializes without rejection. Saves still flow through the
 * strict write schema; the audit reports the contradiction as a
 * fixable finding instead of an unloadable record.
 */
export const EventDraftDataReadSchema = EventDraftDataObjectSchema.extend({
  pricing: PricingSummarySchema.nullable().optional(),
});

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
    venue_country: null,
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
    start_time_unknown: false,
    is_music_event: false,
  };
}
