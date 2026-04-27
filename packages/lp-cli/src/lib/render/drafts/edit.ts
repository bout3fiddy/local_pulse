import type { Draft, EventDraftData } from "@localpulse/api-contracts";

import { formatDryRunValue } from "../../runtime/diff-fields";
import type { FieldChange } from "../../runtime/diff-fields";
import type { Styles } from "../styles";

const TOP_LEVEL_KEYS = ["urls", "ticket_url", "location_hint", "extra_context", "metadata"] as const;

const EVENT_FIELD_ORDER = [
  "title",
  "venue_name",
  "venue_city",
  "event_type",
  "description",
  "description_paragraphs",
  "event_datetime_ranges",
  "tags",
  "performers",
  "lineup_text",
  "pricing",
  "embed_urls",
  "ticketing_url",
  "is_cancelled",
  "is_sold_out",
  "is_postponed",
  "is_music_event",
] as const;

const TRUNCATE = 120;

function truncate(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, max - 3)}...` : value;
}

function display(value: unknown): string {
  return Array.isArray(value) || (typeof value === "object" && value !== null)
    ? JSON.stringify(value)
    : String(value);
}

export function formatEditableDraft(draft: Draft, styles: Styles): string {
  const eventData = draft.event_data ?? null;
  const title = eventData?.title ?? styles.dim("(no title yet)");
  const lines: string[] = [];
  lines.push(`${styles.title("Draft:")} ${styles.dim(draft.id)}`);
  lines.push(`${styles.title("Title:")}  ${title}`);
  lines.push(`${styles.title("Status:")} ${draft.status ?? styles.dim("(unknown)")}`);
  if (draft.error_message) {
    lines.push(`${styles.err("Error:")}  ${draft.error_message}`);
  }
  lines.push("");
  lines.push(styles.section("Top-level fields:"));
  for (const key of TOP_LEVEL_KEYS) {
    const value = draft[key];
    if (value === null || value === undefined) continue;
    lines.push(`  ${styles.dim(key)}: ${truncate(display(value), TRUNCATE)}`);
  }

  if (eventData) {
    lines.push("");
    lines.push(styles.section("Event fields:"));
    for (const key of EVENT_FIELD_ORDER) {
      const value = eventData[key];
      if (value === null || value === undefined) continue;
      if (Array.isArray(value) && value.length === 0) continue;
      lines.push(`  ${styles.dim(key)}: ${truncate(display(value), TRUNCATE)}`);
    }
  }

  lines.push("");
  lines.push(styles.section("To update, use --set:"));
  for (const example of [
    `localpulse drafts edit ${draft.id} --set title="New Title"`,
    `localpulse drafts edit ${draft.id} --set is_sold_out=true`,
    `localpulse drafts edit ${draft.id} --set 'tags=["techno","house"]'`,
    `localpulse drafts edit ${draft.id} --set status=failed --set error_message="manual"`,
    `localpulse drafts edit ${draft.id} --set 'entities=[...]'`,
  ]) {
    lines.push(`  ${styles.code(example)}`);
  }
  lines.push(`  ${styles.dim("(see --help for the full --set field list)")}`);
  return `${lines.join("\n")}\n`;
}

export function formatDraftEditApplied(args: {
  draftId: string;
  status: string | null | undefined;
  baseUrl: string;
  styles: Styles;
}): string {
  const { draftId, status, baseUrl, styles } = args;
  return [
    `${styles.ok("Draft updated:")} ${styles.dim(draftId)}`,
    `${styles.title("Status:")} ${status ?? styles.dim("(unknown)")}`,
    `${styles.title("Edit:")}   ${styles.url(`${baseUrl}/publish/edit/${draftId}`)}`,
    "",
  ].join("\n");
}

export function formatDraftEditDryRun(args: {
  draftId: string | null;
  changes: FieldChange[];
  styles: Styles;
}): string {
  const { draftId, changes, styles } = args;
  const lines: string[] = [];
  lines.push(
    `${styles.hint("Dry run — would update draft")} ${styles.dim(draftId ?? "(unknown)")}.`,
  );
  for (const change of changes) {
    const marker = change.changed ? styles.warn("*") : " ";
    lines.push(
      `  ${marker} ${styles.dim(change.field)}: ${formatDryRunValue(change.before)} ${styles.sep("->")} ${formatDryRunValue(change.after)}`,
    );
  }
  return `${lines.join("\n")}\n`;
}

// re-export for type-only consumers
export type { EventDraftData };
