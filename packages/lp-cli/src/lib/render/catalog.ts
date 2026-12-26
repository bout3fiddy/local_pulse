import type {
  CatalogResponse,
  EventDetail,
  EventsResponse,
} from "@localpulse/api-contracts";

import { formatVenueLocalDateTime } from "./datetime";
import { displayValue, pluralize, safeText } from "./format-value";
import type { Styles } from "./styles";

export function formatCatalogCities(
  catalog: CatalogResponse,
  styles: Styles,
): string {
  const lines: string[] = [];
  lines.push(
    `${styles.title("Local Pulse Catalog")} ${styles.dim(
      `(${pluralize(catalog.total_events, "upcoming event")} across ${catalog.total_cities} ${catalog.total_cities === 1 ? "city" : "cities"})`,
    )}`,
  );
  lines.push("");

  if (catalog.cities.length === 0) {
    lines.push(styles.dim("No upcoming events in catalog."));
    return `${lines.join("\n")}\n`;
  }

  for (const city of catalog.cities) {
    const counts = [
      `${city.upcoming_count} upcoming`,
      `${city.today_count} today`,
      `${city.tomorrow_count} tomorrow`,
      `${city.next_week_count} 7d`,
      `${city.venue_count} venues`,
    ].join(" · ");
    lines.push(
      `  ${styles.title(safeText(city.city))} ${styles.dim(`(${city.slug})`)}  ${styles.dim(counts)}`,
    );
    lines.push(
      `    ${styles.url(city.json_url)}  ${styles.dim("|")}  ${styles.url(city.ics_url)}`,
    );
  }
  lines.push("");
  lines.push(`${styles.dim("MCP:")} ${styles.url(catalog.mcp_url)}`);
  return `${lines.join("\n")}\n`;
}

export function formatEventsList(
  response: EventsResponse,
  styles: Styles,
): string {
  const lines: string[] = [];
  if (response.events.length === 0) {
    lines.push(styles.dim("No matching events."));
    return `${lines.join("\n")}\n`;
  }

  for (const event of response.events) {
    const when = event.event_datetime
      ? formatVenueLocalDateTime(event.event_datetime)
      : "Undated";
    const where = [event.venue_name, event.venue_city].filter(Boolean).join(", ");
    const price = event.pricing?.free
      ? "Free"
      : event.pricing?.amount != null
        ? `${event.pricing.currency ?? "EUR"} ${event.pricing.amount}`
        : null;
    const meta = [when, where, event.event_type, price].filter(Boolean).join(" · ");
    lines.push(`  ${styles.title(safeText(event.title))}`);
    lines.push(`    ${styles.dim(meta)}`);
    lines.push(`    ${styles.dim(`id: ${event.poster_id}`)}`);
  }

  lines.push("");
  const footer = response.has_more && response.next_offset != null
    ? `Showing ${response.count} events — next page: --offset ${response.next_offset}`
    : `Showing ${response.count} events`;
  lines.push(styles.dim(footer));
  return `${lines.join("\n")}\n`;
}

export function formatEventDetail(detail: EventDetail, styles: Styles): string {
  const lines: string[] = [];
  lines.push(styles.title(safeText(detail.event.title)));
  lines.push(styles.dim(`poster_id: ${detail.poster.poster_id}`));
  lines.push("");

  const when = detail.event.event_datetime
    ? formatVenueLocalDateTime(detail.event.event_datetime)
    : "Undated";
  const where = [detail.venue_name, detail.venue_city].filter(Boolean).join(", ");
  lines.push(`When:    ${when}`);
  if (where) lines.push(`Where:   ${safeText(where)}`);
  if (detail.event.event_type) {
    lines.push(`Kind:    ${safeText(detail.event.event_type)}`);
  }
  if (detail.event.pricing) {
    lines.push(`Pricing: ${displayValue(detail.event.pricing)}`);
  }
  if (detail.poster.ticketing_url) {
    lines.push(`Tickets: ${styles.url(detail.poster.ticketing_url)}`);
  }
  if (detail.event.tags && detail.event.tags.length > 0) {
    lines.push(`Tags:    ${detail.event.tags.join(", ")}`);
  }
  if (detail.event.description) {
    lines.push("");
    lines.push(safeText(detail.event.description));
  }
  if (detail.entities.length > 0) {
    lines.push("");
    lines.push(styles.section("Entities"));
    for (const ent of detail.entities) {
      const role = ent.event_role ? ` (${ent.event_role})` : "";
      lines.push(`  - ${safeText(ent.name)}${role}`);
    }
  }
  return `${lines.join("\n")}\n`;
}
