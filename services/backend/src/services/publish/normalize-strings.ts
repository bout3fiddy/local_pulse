/**
 * Decode HTML entities + collapse whitespace on every free-text field of
 * an `EventDraftData` before dedupe runs. Agents forwarded `"Drag &amp;
 * Draw"` verbatim; the UI renders stored text as-is (decoding at render
 * time would be an XSS surface), so we decode at the publish boundary.
 *
 * Entity-decode logic is shared with `htmlUnescape` (used by the
 * search-blob event renderer); string-field normalization reuses
 * `normalizeEventDraftData` for the trim/collapse/dedupe pipeline.
 */

import {
  normalizeEventDraftData,
  type EventDraftData,
} from "@localpulse/api-contracts";

import { htmlUnescape } from "../events/html-unescape";

export { htmlUnescape as decodeHtmlEntities } from "../events/html-unescape";

/** Decode + collapse whitespace + trim. Empty string when input is null. */
export function normalizeString(input: string | null | undefined): string {
  if (input == null) return "";
  return htmlUnescape(input).replace(/\s+/g, " ").trim();
}

/** Nullable variant — returns `null` when the normalized string is empty. */
function decodeOrNull(input: string | null | undefined): string | null {
  if (input == null) return null;
  const out = normalizeString(input);
  return out.length > 0 ? out : null;
}

/** Nullable variant — returns `null` when the normalized string is empty. */
function normalizeNullable(input: string | null | undefined): string | null {
  const out = normalizeString(input);
  return out.length > 0 ? out : null;
}

/**
 * Normalize every free-text field on an `EventDraftData` payload. Wraps
 * the shared `normalizeEventDraftData` trim / collapse / dedupe pipeline
 * with an HTML-entity decode step so that `"Drag &amp; Draw"` and
 * `"Drag & Draw"` converge before dedupe.
 */
export function normalizeEventStrings(data: EventDraftData): EventDraftData {
  const decoded: EventDraftData = {
    ...data,
    title: normalizeString(data.title),
    venue_name: normalizeString(data.venue_name),
    venue_city: decodeOrNull(data.venue_city),
    event_type: decodeOrNull(data.event_type),
    description: decodeOrNull(data.description),
    description_paragraphs: (data.description_paragraphs ?? [])
      .map(normalizeString)
      .filter((p) => p.length > 0),
    performers: (data.performers ?? []).map(normalizeString).filter((p) => p.length > 0),
    lineup_text: decodeOrNull(data.lineup_text),
    entities: (data.entities ?? []).map((entity) => ({
      ...entity,
      name: normalizeString(entity.name),
      entity_type: normalizeString(entity.entity_type),
      description: decodeOrNull(entity.description),
      event_role: decodeOrNull(entity.event_role),
    })),
  };
  return normalizeEventDraftData(decoded);
}
