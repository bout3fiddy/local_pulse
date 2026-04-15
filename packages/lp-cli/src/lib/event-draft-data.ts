/**
 * EventDraftData — the canonical event JSON shape submitted to /api/drafts
 * and /api/drafts/{id}/publish in the new world.
 *
 * SOURCE OF TRUTH: this type mirrors
 *   src/local_pulse/ingestion/core/event_draft_data.py:EventDraftData
 * and the corresponding `EditableEventFields` in cli-read-types.ts. Keep them
 * in sync — the CLI `ingest` command and the webapp form both serialize into
 * this exact shape.
 */

const KNOWN_ENTITY_FIELDS: ReadonlySet<string> = new Set([
  "name", "entity_type", "description", "event_role", "links",
]);
const ACCEPTED_ENTITY_FIELDS_STR = [...KNOWN_ENTITY_FIELDS].join(", ");

const MAX_ENTITY_LINKS = 10;
const MAX_ENTITY_LINK_TYPE_LENGTH = 64;
const MAX_ENTITY_LINK_URL_LENGTH = 2000;

const KNOWN_ROOT_FIELDS: ReadonlySet<string> = new Set([
  "title", "event_datetime_ranges", "venue_name", "venue_city",
  "event_type", "tags", "description", "description_paragraphs",
  "performers", "lineup_text", "pricing", "embed_urls",
  "ticketing_url", "entities", "is_cancelled", "is_sold_out", "is_postponed",
]);
const ACCEPTED_ROOT_FIELDS_STR = [...KNOWN_ROOT_FIELDS].join(", ");

export type EmbedPlatform = "spotify" | "soundcloud" | "youtube";

export type EventDateRange = {
  start: string; // ISO 8601 datetime
  stop?: string | null;
};

export type EventPricing = {
  free?: boolean;
  amount?: number | null;
  currency?: string | null;
};

export type EventEmbedUrl = {
  url: string;
  platform: EmbedPlatform;
};

export type EntityLink = {
  type: string;
  url: string;
};

export type EventEntityDraft = {
  name: string;
  entity_type: string;
  description?: string | null;
  event_role?: string | null;
  links?: EntityLink[] | null;
};

export type EventDraftData = {
  title: string;
  event_datetime_ranges: EventDateRange[];
  venue_name: string;
  venue_city?: string | null;
  event_type?: string | null;
  tags?: string[];
  description?: string | null;
  description_paragraphs?: string[];
  performers?: string[];
  lineup_text?: string | null;
  pricing?: EventPricing | null;
  embed_urls?: EventEmbedUrl[];
  ticketing_url?: string | null;
  entities?: EventEntityDraft[];
  is_cancelled?: boolean;
  is_sold_out?: boolean;
  is_postponed?: boolean;
};

const EMBED_PLATFORMS: ReadonlySet<string> = new Set<EmbedPlatform>([
  "spotify",
  "soundcloud",
  "youtube",
]);

export type ValidationFinding = {
  field: string;
  message: string;
};

/**
 * Lightweight client-side validation of an EventDraftData payload before we
 * ship it to the backend. The backend's Pydantic model is the authoritative
 * validator; this just lets the CLI catch obvious errors fast.
 */
export function validateEventDraftData(value: unknown): {
  ok: boolean;
  data?: EventDraftData;
  findings: ValidationFinding[];
} {
  const findings: ValidationFinding[] = [];

  if (!isPlainObject(value)) {
    return {
      ok: false,
      findings: [{ field: "(root)", message: "Expected a JSON object" }],
    };
  }

  const candidate = value as Record<string, unknown>;

  for (const key of Object.keys(candidate)) {
    if (!KNOWN_ROOT_FIELDS.has(key)) {
      findings.push({
        field: key,
        message: `Unknown field '${key}'. Accepted fields: ${ACCEPTED_ROOT_FIELDS_STR}`,
      });
    }
  }

  const title = candidate.title;
  if (typeof title !== "string" || title.trim().length === 0) {
    findings.push({ field: "title", message: "title is required and must be a non-empty string" });
  } else if (title.length > 200) {
    findings.push({ field: "title", message: "title must be 200 characters or fewer" });
  }

  const venueName = candidate.venue_name;
  if (typeof venueName !== "string" || venueName.trim().length === 0) {
    findings.push({
      field: "venue_name",
      message: "venue_name is required and must be a non-empty string",
    });
  } else if (venueName.length > 200) {
    findings.push({ field: "venue_name", message: "venue_name must be 200 characters or fewer" });
  }

  const ranges = candidate.event_datetime_ranges;
  if (!Array.isArray(ranges) || ranges.length === 0) {
    findings.push({
      field: "event_datetime_ranges",
      message: "event_datetime_ranges must contain at least one (start, stop?) entry",
    });
  } else {
    for (const [index, raw] of ranges.entries()) {
      if (!isPlainObject(raw)) {
        findings.push({
          field: `event_datetime_ranges[${index}]`,
          message: "Each datetime range must be an object with a start field",
        });
        continue;
      }
      const startValue = (raw as Record<string, unknown>).start;
      const stopValue = (raw as Record<string, unknown>).stop;
      if (typeof startValue !== "string" || !isValidIso(startValue)) {
        findings.push({
          field: `event_datetime_ranges[${index}].start`,
          message: "start must be an ISO 8601 datetime string",
        });
      }
      if (stopValue != null && typeof stopValue !== "string") {
        findings.push({
          field: `event_datetime_ranges[${index}].stop`,
          message: "stop must be an ISO 8601 datetime string when present",
        });
      } else if (typeof stopValue === "string") {
        if (!isValidIso(stopValue)) {
          findings.push({
            field: `event_datetime_ranges[${index}].stop`,
            message: "stop must be a valid ISO 8601 datetime string",
          });
        } else if (typeof startValue === "string" && new Date(stopValue) < new Date(startValue)) {
          findings.push({
            field: `event_datetime_ranges[${index}].stop`,
            message: "stop must not be earlier than start",
          });
        }
      }
    }
  }

  if (candidate.tags != null) {
    if (!isStringArray(candidate.tags)) {
      findings.push({ field: "tags", message: "tags must be an array of strings" });
    }
  }

  if (candidate.performers != null && !isStringArray(candidate.performers)) {
    findings.push({ field: "performers", message: "performers must be an array of strings" });
  }

  if (candidate.entities != null) {
    if (!Array.isArray(candidate.entities)) {
      findings.push({ field: "entities", message: "entities must be an array of objects" });
    } else {
      for (const [index, raw] of candidate.entities.entries()) {
        if (!isPlainObject(raw)) {
          findings.push({ field: `entities[${index}]`, message: "Each entity must be an object" });
          continue;
        }
        const ent = raw as Record<string, unknown>;
        if (typeof ent.name !== "string" || ent.name.trim().length === 0) {
          findings.push({ field: `entities[${index}].name`, message: "entity name is required" });
        }
        if (typeof ent.entity_type !== "string" || ent.entity_type.trim().length === 0) {
          findings.push({
            field: `entities[${index}].entity_type`,
            message: "entity_type is required",
          });
        }

        if (ent.links != null) {
          if (!Array.isArray(ent.links)) {
            findings.push({
              field: `entities[${index}].links`,
              message: "entity links must be an array of {type, url} objects",
            });
          } else if (ent.links.length > MAX_ENTITY_LINKS) {
            findings.push({
              field: `entities[${index}].links`,
              message: `entity links must be ${MAX_ENTITY_LINKS} entries or fewer`,
            });
          } else {
            for (const [linkIdx, linkEntry] of (ent.links as unknown[]).entries()) {
              if (!isPlainObject(linkEntry)) {
                findings.push({
                  field: `entities[${index}].links[${linkIdx}]`,
                  message: "Each entity link must be an object with 'type' and 'url' string fields",
                });
                continue;
              }
              const link = linkEntry as Record<string, unknown>;
              const type = link.type;
              const url = link.url;
              if (typeof type !== "string" || type.trim().length === 0) {
                findings.push({
                  field: `entities[${index}].links[${linkIdx}].type`,
                  message: "entity link type must be a non-empty string",
                });
              } else if (type.length > MAX_ENTITY_LINK_TYPE_LENGTH) {
                findings.push({
                  field: `entities[${index}].links[${linkIdx}].type`,
                  message: `entity link type must be ${MAX_ENTITY_LINK_TYPE_LENGTH} characters or fewer`,
                });
              }
              if (typeof url !== "string" || url.trim().length === 0) {
                findings.push({
                  field: `entities[${index}].links[${linkIdx}].url`,
                  message: "entity link url must be a non-empty string",
                });
              } else if (url.length > MAX_ENTITY_LINK_URL_LENGTH) {
                findings.push({
                  field: `entities[${index}].links[${linkIdx}].url`,
                  message: `entity link url must be ${MAX_ENTITY_LINK_URL_LENGTH} characters or fewer`,
                });
              }
              for (const extraKey of Object.keys(link)) {
                if (extraKey !== "type" && extraKey !== "url") {
                  findings.push({
                    field: `entities[${index}].links[${linkIdx}].${extraKey}`,
                    message: `unknown entity link field '${extraKey}' (accepted: type, url)`,
                  });
                }
              }
            }
          }
        }

        for (const key of Object.keys(ent)) {
          if (!KNOWN_ENTITY_FIELDS.has(key)) {
            findings.push({
              field: `entities[${index}].${key}`,
              message: `unknown entity field '${key}'. Accepted fields: ${ACCEPTED_ENTITY_FIELDS_STR}`,
            });
          }
        }
      }
    }
  }

  if (candidate.description_paragraphs != null && !isStringArray(candidate.description_paragraphs)) {
    findings.push({
      field: "description_paragraphs",
      message: "description_paragraphs must be an array of strings",
    });
  }

  if (candidate.embed_urls != null) {
    if (!Array.isArray(candidate.embed_urls)) {
      findings.push({ field: "embed_urls", message: "embed_urls must be an array of objects" });
    } else {
      for (const [index, raw] of candidate.embed_urls.entries()) {
        if (!isPlainObject(raw)) {
          findings.push({
            field: `embed_urls[${index}]`,
            message: "Each embed must be an object with url and platform fields",
          });
          continue;
        }
        const urlValue = (raw as Record<string, unknown>).url;
        const platformValue = (raw as Record<string, unknown>).platform;
        if (typeof urlValue !== "string" || urlValue.length === 0) {
          findings.push({
            field: `embed_urls[${index}].url`,
            message: "embed_urls.url is required",
          });
        }
        if (typeof platformValue !== "string" || !EMBED_PLATFORMS.has(platformValue)) {
          findings.push({
            field: `embed_urls[${index}].platform`,
            message: "platform must be one of spotify, soundcloud, youtube",
          });
        }
      }
    }
  }

  if (candidate.pricing != null) {
    if (!isPlainObject(candidate.pricing)) {
      findings.push({ field: "pricing", message: "pricing must be an object" });
    } else {
      const pricing = candidate.pricing as Record<string, unknown>;
      if (pricing.amount != null && (typeof pricing.amount !== "number" || pricing.amount < 0)) {
        findings.push({ field: "pricing.amount", message: "pricing.amount must be a non-negative number" });
      }
      if (pricing.currency != null && typeof pricing.currency !== "string") {
        findings.push({ field: "pricing.currency", message: "pricing.currency must be a string" });
      }
      if (pricing.free != null && typeof pricing.free !== "boolean") {
        findings.push({ field: "pricing.free", message: "pricing.free must be a boolean" });
      }
    }
  }

  for (const flag of ["is_cancelled", "is_sold_out", "is_postponed"] as const) {
    if (candidate[flag] != null && typeof candidate[flag] !== "boolean") {
      findings.push({ field: flag, message: `${flag} must be a boolean` });
    }
  }

  if (findings.length > 0) {
    return { ok: false, findings };
  }
  return { ok: true, data: candidate as EventDraftData, findings: [] };
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function isValidIso(value: string): boolean {
  const ts = Date.parse(value);
  return !Number.isNaN(ts);
}

/**
 * Read an event JSON file (or stdin when path === "-") and return the raw
 * parsed value (validation runs separately).
 */
export async function readEventDraftDataFile(path: string): Promise<unknown> {
  if (path === "-") {
    const { stdin } = await import("node:process");
    let buffer = "";
    for await (const chunk of stdin as AsyncIterable<Buffer>) {
      buffer += chunk.toString("utf-8");
    }
    return JSON.parse(buffer);
  }
  const { readFile } = await import("node:fs/promises");
  const contents = await readFile(path, "utf-8");
  return JSON.parse(contents);
}
