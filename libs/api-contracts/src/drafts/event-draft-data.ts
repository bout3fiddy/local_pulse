/**
 * EventDraftData — the canonical event JSON shape submitted to
 * `POST /api/drafts/{id}` (autosave) and `POST /api/drafts/{id}/publish`.
 *
 * SOURCE OF TRUTH (ported from):
 *   `src/local_pulse/ingestion/core/event_draft_data.py`
 *
 * All validators are faithful ports of the Pydantic field/model validators:
 *   - `DateRange` rejects `stop < start`.
 *   - Description paragraphs: strip, drop empties, enforce per-paragraph cap.
 *   - Performers: trim, drop empties, case-insensitive dedupe.
 *   - `event_type`: trim + lowercase, `""` → null.
 *   - Top-level `.strict()` ensures unknown fields are rejected (Pydantic
 *     `extra="forbid"`).
 */
import { z } from "zod";

// --- Limits (match `event_draft_data.py`) -----------------------------------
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
// NOTE: The Pydantic model accepts any ISO-8601 datetime (with or without
// offset) because Python's `datetime` parser is permissive. We keep the same
// leniency here (string, not DateTimeAmsterdam) so historical drafts that
// lack offsets continue to validate; the stricter `DateTimeAmsterdam` is
// used on outbound event responses where we control the emission.

export const DateRangeSchema = z
  .object({
    start: z.string().datetime({ offset: true, local: true }),
    stop: z.string().datetime({ offset: true, local: true }).nullable().optional(),
  })
  .strict()
  .superRefine((value, ctx) => {
    if (value.stop == null) return;
    // Compare as epoch millis; Date.parse handles both offset and naive ISO.
    const start = Date.parse(value.start);
    const stop = Date.parse(value.stop);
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
// `free` is optional on the wire (backend defaults to false when absent);
// keeping it optional in the TS type mirrors the pre-port `EventPricing`
// interface that the Publish form relies on.
export const DraftPricingSchema = z
  .object({
    free: z.boolean().optional(),
    amount: z.number().min(0).nullable().optional(),
    currency: z.string().max(8).nullable().optional(),
  })
  .strict();

export type DraftPricing = z.infer<typeof DraftPricingSchema>;

// --- EmbedUrl ---------------------------------------------------------------
export const EmbedUrlSchema = z
  .object({
    url: z.string().min(1).max(MAX_EMBED_URL_LENGTH),
    platform: z.enum(EMBED_PLATFORMS),
  })
  .strict();

export type EmbedUrl = z.infer<typeof EmbedUrlSchema>;

// --- EntityLink -------------------------------------------------------------
// We keep this as a plain `{type, url}` shape (no transform pipe). Pydantic
// runs `str_strip_whitespace=True` server-side when it receives the request;
// the wire contract itself is still `{type: string, url: string}`.
export const EntityLinkSchema = z
  .object({
    type: z.string().min(1).max(MAX_ENTITY_LINK_TYPE_LENGTH),
    url: z.string().min(1).max(MAX_ENTITY_LINK_URL_LENGTH),
  })
  .strict();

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
// transform-free keeps the inferred TS type straightforward and compatible
// with the frontend form types that existed before the port.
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
  })
  .strict();

export type EventDraftData = z.infer<typeof EventDraftDataSchema>;

/**
 * Apply the same normalizers the Pydantic model runs server-side:
 *   - event_type → trim + lowercase, `""` → null
 *   - description_paragraphs → trim + drop empties
 *   - performers → trim + drop empties + case-insensitive dedupe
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
