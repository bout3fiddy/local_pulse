import { formatDryRunValue } from "../../runtime/diff-fields";
import type { FieldChange } from "../../runtime/diff-fields";
import type { EditableResult, ReplaceEntitiesResult } from "../../wire";
import type { Styles } from "../styles";

const FIELD_ORDER = [
  "title",
  "description",
  "event_datetime",
  "event_datetimes",
  "venue_city",
  "ticketing_url",
  "pricing",
  "is_cancelled",
  "is_sold_out",
  "is_postponed",
  "event_type",
  "tags",
  "lineup_text",
  "description_paragraphs",
  "embed_urls",
] as const;

const TRUNCATE_VALUE = 120;
const TRUNCATE_DESC = 80;

function truncate(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, max - 3)}...` : value;
}

function display(value: unknown): string {
  return Array.isArray(value) || (typeof value === "object" && value !== null)
    ? JSON.stringify(value)
    : String(value);
}

export function formatEditableEvent(editable: EditableResult, styles: Styles): string {
  const { event, media } = editable;
  const lines: string[] = [];
  lines.push(`${styles.title("Event:")} ${event.title ?? styles.dim("(no title)")}`);
  lines.push(`${styles.title("Poster:")} ${styles.dim(editable.poster_id)}`);
  lines.push("");

  lines.push(styles.section("Event fields:"));
  for (const key of FIELD_ORDER) {
    const value = event[key];
    if (value === null || value === undefined) continue;
    lines.push(`  ${styles.dim(key)}: ${truncate(display(value), TRUNCATE_VALUE)}`);
  }

  if (event.entities?.length) {
    lines.push("");
    lines.push(styles.section("Entities:"));
    for (const ent of event.entities) {
      const role = ent.event_role ? styles.dim(` (${ent.event_role})`) : "";
      lines.push(
        `  ${styles.dim(`[${ent.entity_id}]`)} ${styles.title(ent.name)} ${styles.sep("—")} ${ent.entity_type}${role}`,
      );
      if (ent.description) {
        lines.push(`       ${styles.dim(truncate(ent.description, TRUNCATE_DESC))}`);
      }
    }
  }

  if (media.length > 0) {
    lines.push("");
    lines.push(styles.section("Media:"));
    for (const item of media) {
      const primary = item.is_primary ? styles.ok(" [primary]") : "";
      lines.push(`  ${styles.dim(item.id)}  ${item.media_type}${primary}`);
    }
  }

  lines.push("");
  lines.push(styles.section("To update, use --set:"));
  lines.push(
    `  ${styles.code(`localpulse events edit ${editable.poster_id} --set title="New Title"`)}`,
  );
  lines.push(
    `  ${styles.code(`localpulse events edit ${editable.poster_id} --set is_sold_out=true`)}`,
  );
  lines.push(
    `  ${styles.code(`localpulse events edit ${editable.poster_id} --set 'tags=["techno","house"]'`)}`,
  );
  lines.push(
    `  ${styles.code(`localpulse events edit ${editable.poster_id} --set 'entities=[...]'`)}  ${styles.dim("(atomic replace; see --help)")}`,
  );
  return `${lines.join("\n")}\n`;
}

export function formatEventEditApplied(args: {
  eventResult: unknown;
  replaced: ReplaceEntitiesResult | null;
  styles: Styles;
}): string {
  const { eventResult, replaced, styles } = args;
  const lines: string[] = [];
  if (eventResult !== undefined) lines.push(styles.ok("Event updated."));
  if (replaced) lines.push(`${styles.ok("Entities replaced")} ${styles.dim(`(${replaced.count}).`)}`);
  return lines.length === 0 ? "" : `${lines.join("\n")}\n`;
}

export function formatDryRunEventEdit(args: {
  posterId: string;
  changes: FieldChange[];
  styles: Styles;
}): string {
  const { posterId, changes, styles } = args;
  const lines: string[] = [];
  lines.push(`${styles.hint("Dry run — would update event")} ${styles.dim(posterId)}.`);
  for (const change of changes) {
    const marker = change.changed ? styles.warn("*") : " ";
    lines.push(
      `  ${marker} ${styles.dim(change.field)}: ${formatDryRunValue(change.before)} ${styles.sep("->")} ${formatDryRunValue(change.after)}`,
    );
  }
  return `${lines.join("\n")}\n`;
}
