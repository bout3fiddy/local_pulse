import type { CliTimeIntent } from "@localpulse/api-contracts";

import type { SearchEventCard } from "../wire";
import { bucketByDate, formatBucketHeader, formatVenueLocalDateTime } from "./datetime";
import { safeText } from "./format-value";
import type { Styles } from "./styles";

export type SearchRenderOpts = {
  query: string;
  city: string | undefined;
  time_intent: CliTimeIntent | undefined;
  /** Timezone for date rendering and bucket boundaries. Defaults to the
   *  frontend's Europe/Amsterdam if the caller did not pass `--tz`. */
  timezone?: string | undefined;
};

export type SearchRenderInput = {
  results: SearchEventCard[];
  next_cursor: number | null;
};

export function formatSearchResults(
  result: SearchRenderInput,
  opts: SearchRenderOpts,
  styles: Styles,
  now: Date = new Date(),
): string {
  if (result.results.length === 0) return "No events found.\n";

  const lines: string[] = [];
  const intent = opts.time_intent ?? "all";
  const cityLabel = opts.city ?? "any city";
  const countLabel = result.results.length === 1 ? "result" : "results";
  lines.push(styles.hint(`${intent} · ${cityLabel} · ${result.results.length} ${countLabel}`));
  lines.push("");

  const buckets = bucketByDate(result.results, (c) => c.event_datetime ?? null, now, opts.timezone);
  for (const bucket of buckets) {
    lines.push(formatBucketHeader(bucket.key, styles));
    for (const card of bucket.items) {
      const title = card.title ? safeText(card.title) : "Untitled";
      const venueName = card.venue_name ? safeText(card.venue_name) : null;
      const venueCity = card.venue_city ? safeText(card.venue_city) : null;
      const url = safeText(card.frontend_url);
      lines.push(`  ${styles.title(title)}`);
      const dateText = card.event_datetime
        ? styles.date(formatVenueLocalDateTime(card.event_datetime, opts.timezone))
        : styles.dim("(undated)");
      const venueText =
        venueName && venueCity
          ? `${dateText}  ${styles.sep("·")}  ${venueName}, ${styles.dim(venueCity)}`
          : venueName
            ? `${dateText}  ${styles.sep("·")}  ${venueName}`
            : dateText;
      lines.push(`  ${venueText}`);
      lines.push(`  ${styles.url(url)}`);
      lines.push("");
    }
  }
  if (result.next_cursor !== null) {
    lines.push(
      styles.hint(`(more: localpulse events search "${opts.query}" --cursor ${result.next_cursor})`),
    );
    lines.push("");
  }
  return lines.join("\n");
}
