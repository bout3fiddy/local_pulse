import type { FieldChange } from "../../runtime/diff-fields";
import type { EditableResult, ReplaceEntitiesResult } from "../../wire";
import { formatDryRunRow } from "../diff-row";
import { displayValue, safeText, truncate } from "../format-value";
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

export function formatEditableEvent(editable: EditableResult, styles: Styles): string {
  const { event, media } = editable;
  const lines: string[] = [];
  lines.push(`${styles.title("Event:")} ${event.title ? safeText(event.title) : styles.dim("(no title)")}`);
  lines.push(`${styles.title("Poster:")} ${styles.dim(safeText(editable.poster_id))}`);
  lines.push("");

  lines.push(styles.section("Event fields:"));
  for (const key of FIELD_ORDER) {
    const value = event[key];
    if (value === null || value === undefined) continue;
    lines.push(`  ${styles.dim(key)}: ${truncate(displayValue(value), TRUNCATE_VALUE)}`);
  }

  if (event.entities?.length) {
    lines.push("");
    lines.push(styles.section("Entities:"));
    for (const ent of event.entities) {
      const role = ent.event_role ? styles.dim(` (${safeText(ent.event_role)})`) : "";
      lines.push(
        `  ${styles.dim(`[${ent.entity_id}]`)} ${styles.title(safeText(ent.name))} ${styles.sep("—")} ${safeText(ent.entity_type)}${role}`,
      );
      if (ent.description) {
        lines.push(`       ${styles.dim(truncate(safeText(ent.description), TRUNCATE_DESC))}`);
      }
    }
  }

  if (media.length > 0) {
    lines.push("");
    lines.push(styles.section("Media:"));
    for (const item of media) {
      const primary = item.is_primary ? styles.ok(" [primary]") : "";
      lines.push(`  ${styles.dim(safeText(item.id))}  ${safeText(item.media_type)}${primary}`);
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
  persistence?: {
    code: "edit_applied" | "edit_partial" | "edit_noop";
    fields_unchanged?: readonly string[];
  };
  styles: Styles;
}): string {
  const { eventResult, replaced, persistence, styles } = args;
  const code = persistence?.code ?? "edit_applied";
  if (code === "edit_noop") {
    return [
      styles.hint("No-op: the patch matched the existing values."),
      styles.dim(
        "Run `localpulse events show <id>` and verify the requested fields if you expected a change.",
      ),
    ].join("\n") + "\n";
  }
  if (code === "edit_partial") {
    const lines = [
      styles.hint("Partial update: some fields persisted, some did not."),
    ];
    if (persistence?.fields_unchanged && persistence.fields_unchanged.length > 0) {
      lines.push(
        styles.dim(`Unchanged: ${persistence.fields_unchanged.join(", ")}`),
      );
    }
    lines.push(
      styles.dim(
        "Run `localpulse events show <id>` to confirm — listed fields may have matched the request, or the server may have rejected them silently.",
      ),
    );
    return `${lines.join("\n")}\n`;
  }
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
  lines.push(`${styles.hint("Dry run — would update event")} ${styles.dim(safeText(posterId))}.`);
  for (const change of changes) {
    lines.push(formatDryRunRow(change, styles));
  }
  return `${lines.join("\n")}\n`;
}
