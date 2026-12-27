/**
 * Non-HTML representations of a canonical event page.
 *
 * JSON + Markdown emitters both work off the same `EventPageDocument` so
 * the two representations stay in lock-step; adding a field to one branch
 * without the other is a type error.
 */

import {
  isRun,
  type EventDateRangeRead,
  type EventDetail,
  type EventPageDocument,
} from "@localpulse/api-contracts";

import {
  normalizeNonemptyStrings,
  type EventPageMetadata,
} from "./metadata";

export function buildEventPageDocument(
  detail: EventDetail,
  metadata: EventPageMetadata,
): EventPageDocument {
  const event = detail.event;
  return {
    poster_id: detail.poster.poster_id,
    event_id: event.event_id,
    title: metadata.title,
    description: event.description,
    canonical_url: metadata.canonical_url,
    canonical_path: metadata.canonical_path,
    event_datetime: event.event_datetime,
    event_datetimes: event.event_datetimes,
    event_datetime_ranges: event.event_datetime_ranges ?? null,
    event_datetime_display: metadata.event_datetime_display,
    venue_name: metadata.venue_name,
    venue_city: detail.venue_city,
    venue_address: metadata.venue_address,
    venue_maps_url: detail.venue_maps_url,
    performers: metadata.performers,
    entities: detail.entities,
    tags: normalizeNonemptyStrings(event.tags),
    moods: normalizeNonemptyStrings(event.moods),
    ticket_url: metadata.ticket_url,
    embed_urls: event.embed_urls ?? [],
    poster_url: metadata.image_url ?? detail.poster_url,
    poster_image_width: metadata.image_width,
    poster_image_height: metadata.image_height,
    poster_media: detail.poster_media,
    is_cancelled: event.is_cancelled,
    is_sold_out: event.is_sold_out,
    is_postponed: event.is_postponed,
    start_time_unknown: event.start_time_unknown,
  };
}

export function buildEventJsonBody(doc: EventPageDocument): string {
  return JSON.stringify(doc);
}

function formatStatusLine(doc: EventPageDocument): string | null {
  const flags: string[] = [];
  if (doc.is_cancelled) flags.push("**Cancelled**");
  if (doc.is_postponed) flags.push("**Postponed**");
  if (doc.is_sold_out) flags.push("**Sold out**");
  return flags.length > 0 ? flags.join(" · ") : null;
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function formatRange(range: EventDateRangeRead): string {
  const span = range.stop ? `${range.start} → ${range.stop}` : range.start;
  if (!isRun(range)) return span;
  const days = (range.weekdays ?? []).map((day) => WEEKDAYS[day - 1]).join(", ");
  const closed = range.except?.length ? `, not on ${range.except.join(", ")}` : "";
  return `${span} (${days}${closed})`;
}

function formatVenueLine(doc: EventPageDocument): string | null {
  const parts: string[] = [];
  if (doc.venue_name) parts.push(doc.venue_name);
  if (doc.venue_city && doc.venue_city !== doc.venue_name) parts.push(doc.venue_city);
  if (parts.length === 0) return null;
  const text = parts.join(", ");
  return doc.venue_maps_url ? `[${text}](${doc.venue_maps_url})` : text;
}

function formatEmbeds(doc: EventPageDocument): string | null {
  if (doc.embed_urls.length === 0) return null;
  const lines = doc.embed_urls.map(
    (e) => `- ${e.platform}: ${e.url}${e.context ? ` (${e.context})` : ""}`,
  );
  return lines.join("\n");
}

/**
 * Intentionally terse — an agent pulling markdown gets enough structured
 * prose to summarize or cite without re-fetching JSON.
 */
export function buildEventMarkdownBody(doc: EventPageDocument): string {
  const lines: string[] = [];
  lines.push(`# ${doc.title}`);
  lines.push("");

  const status = formatStatusLine(doc);
  if (status) {
    lines.push(status);
    lines.push("");
  }

  // Each metadata field is its own paragraph — we separate with blank
  // lines so strict GFM/CommonMark renderers don't collapse consecutive
  // `**Field:** value` lines into a single soft-break paragraph.
  const metadata: string[] = [];

  const ranges = doc.event_datetime_ranges;
  if (doc.event_datetime_display) {
    metadata.push(
      `**When:** ${doc.event_datetime_display}${doc.start_time_unknown ? " (start time not found, check the event page)" : ""}`,
    );
  } else if (doc.event_datetime) {
    metadata.push(`**When:** ${doc.event_datetime}`);
  } else if (ranges && ranges.length > 0) {
    // Range-only events (no primary datetime, no display) would otherwise
    // drop all timing info from the markdown representation.
    metadata.push(`**When:** ${formatRange(ranges[0]!)}`);
  }

  if (ranges && (ranges.length > 1 || ranges.some(isRun))) {
    const rangeList = ranges.map(formatRange).map((r) => `- ${r}`).join("\n");
    metadata.push(`**Schedule:**\n${rangeList}`);
  }

  const venueLine = formatVenueLine(doc);
  if (venueLine) metadata.push(`**Where:** ${venueLine}`);

  if (doc.performers.length > 0) {
    metadata.push(`**Performers:** ${doc.performers.join(", ")}`);
  }

  if (doc.tags.length > 0) {
    metadata.push(`**Tags:** ${doc.tags.join(", ")}`);
  }

  if (doc.ticket_url) {
    metadata.push(`**Tickets:** ${doc.ticket_url}`);
  }

  for (const entry of metadata) {
    lines.push(entry);
    lines.push("");
  }

  if (doc.description) {
    lines.push("");
    lines.push("## About");
    lines.push(doc.description);
  }

  const embeds = formatEmbeds(doc);
  if (embeds) {
    lines.push("");
    lines.push("## Links");
    lines.push(embeds);
  }

  lines.push("");
  lines.push("---");
  lines.push(`Poster: ${doc.poster_url}`);
  lines.push(`Canonical URL: ${doc.canonical_url}`);

  return lines.join("\n") + "\n";
}
