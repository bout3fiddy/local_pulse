import type { CliTimeIntent } from "@localpulse/api-contracts";

import type { SearchEventCard } from "../wire";
import { bucketByDate, formatBucketHeader, formatVenueLocalDateTime } from "./datetime";
import type { Styles } from "./styles";

export type SearchRenderOpts = {
  query: string;
  city: string | undefined;
  time_intent: CliTimeIntent | undefined;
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

  const buckets = bucketByDate(result.results, (c) => c.event_datetime ?? null, now);
  for (let i = 0; i < buckets.length; i++) {
    const bucket = buckets[i]!;
    if (i > 0) lines.push("");
    lines.push(formatBucketHeader(bucket.key, styles));
    for (const card of bucket.items) {
      lines.push(`  ${styles.title(card.title ?? "Untitled")}`);
      const dateText = card.event_datetime
        ? styles.date(formatVenueLocalDateTime(card.event_datetime))
        : styles.dim("(undated)");
      const venueText =
        card.venue_name && card.venue_city
          ? `${dateText}  ${styles.sep("·")}  ${card.venue_name}, ${styles.dim(card.venue_city)}`
          : card.venue_name
            ? `${dateText}  ${styles.sep("·")}  ${card.venue_name}`
            : dateText;
      lines.push(`  ${venueText}`);
      lines.push(`  ${styles.url(card.frontend_url)}`);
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
