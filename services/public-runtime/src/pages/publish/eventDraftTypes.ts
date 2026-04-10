/**
 * EventDraftData — the canonical event JSON shape submitted to /api/drafts
 * and /api/drafts/{id}/publish in the new world.
 *
 * SOURCE OF TRUTH: this type mirrors
 *   src/local_pulse/ingestion/core/event_draft_data.py:EventDraftData
 * and the corresponding type in
 *   packages/lp-cli/src/lib/event-draft-data.ts.
 *
 * Keep all three in sync — the CLI `publish` command, the webapp form, and
 * the backend PublishService all serialize/deserialize the same JSON.
 */

export type EmbedPlatform = "spotify" | "soundcloud" | "youtube";

export interface EventDateRange {
  start: string; // ISO 8601 datetime
  stop?: string | null;
}

export interface EventPricing {
  free?: boolean;
  amount?: number | null;
  currency?: string | null;
}

export interface EventEmbedUrl {
  url: string;
  platform: EmbedPlatform;
}

export interface EventEntityDraft {
  name: string;
  entity_type: EntityTypeName;
  description?: string | null;
  event_role?: string | null;
  social_media?: Record<string, string> | null;
  urls?: Array<{ type: string; url: string }>;
}

export const ENTITY_TYPE_OPTIONS = [
  "musical_performer",
  "performer",
  "venue",
  "organization",
  "event",
] as const;

export type EntityTypeName = (typeof ENTITY_TYPE_OPTIONS)[number];

export interface EventDraftData {
  title: string;
  event_datetime_ranges: EventDateRange[];
  venue_name: string;
  venue_city?: string | null;
  event_type?: string | null;
  tags: string[];
  description?: string | null;
  description_paragraphs: string[];
  performers: string[];
  lineup_text?: string | null;
  pricing?: EventPricing | null;
  embed_urls: EventEmbedUrl[];
  ticketing_url?: string | null;
  entities: EventEntityDraft[];
  is_cancelled: boolean;
  is_sold_out: boolean;
  is_postponed: boolean;
}

export const EMBED_PLATFORMS: readonly EmbedPlatform[] = [
  "spotify",
  "soundcloud",
  "youtube",
];

export const EVENT_TYPE_SUGGESTIONS: readonly string[] = [
  "concert",
  "club night",
  "exhibition",
  "festival",
  "talk",
  "screening",
  "workshop",
  "market",
  "performance",
  "other",
];

/**
 * Build an empty EventDraftData with the safe defaults the form starts from.
 */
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

/**
 * Detect the embed platform from a URL. Used by the EmbedUrlsInput component
 * so the user only has to paste a URL.
 */
export function detectEmbedPlatform(url: string): EmbedPlatform | null {
  const trimmed = url.trim().toLowerCase();
  if (!trimmed) return null;
  if (trimmed.includes("open.spotify.com") || trimmed.includes("spotify.com")) {
    return "spotify";
  }
  if (trimmed.includes("soundcloud.com")) {
    return "soundcloud";
  }
  if (
    trimmed.includes("youtube.com") ||
    trimmed.includes("youtu.be") ||
    trimmed.includes("music.youtube.com")
  ) {
    return "youtube";
  }
  return null;
}
