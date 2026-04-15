import { stdout } from "node:process";

import { hasOption, readStringArrayOption, type parseArgv } from "../lib/argv";
import { requireTokenForEnv } from "../lib/auth";
import { fetchEditable, patchEvent } from "../lib/cli-read-client";
import type { EditableResult } from "../lib/cli-read-types";
import type { ResolvedEnv } from "../lib/config";
import { editHelp } from "../help";

export async function runEdit(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(editHelp());
    return;
  }

  const subcommand = parsed.positionals[0];

  if (!subcommand) {
    throw new Error("Usage: localpulse edit <poster_id> [options]. Run `localpulse edit --help` for details.");
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = env.api_url;
  const token = await requireTokenForEnv(env);
  const posterId = subcommand;

  // If --set is present, this is an update; otherwise show editable fields
  const setValues = readStringArrayOption(parsed, "set");

  if (setValues && setValues.length > 0) {
    const fields = parseSetFlags(setValues);
    const result = await patchEvent(apiUrl, token, posterId, fields);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify(result, null, 2)}\n`);
    } else {
      stdout.write("Event updated.\n");
    }
    return;
  }

  // Default: show editable fields
  const editable = await fetchEditable(apiUrl, token, posterId);
  if (jsonOutput) {
    stdout.write(`${JSON.stringify(editable, null, 2)}\n`);
    return;
  }
  printEditable(editable);
}

function parseSetFlags(pairs: string[]): Record<string, unknown> {
  const fields: Record<string, unknown> = {};
  for (const pair of pairs) {
    const eqIdx = pair.indexOf("=");
    if (eqIdx === -1) {
      throw new Error(`Invalid --set format: "${pair}". Expected key=value (e.g. --set title="New Title").`);
    }
    const key = pair.slice(0, eqIdx).trim();
    const rawValue = pair.slice(eqIdx + 1);
    if (!key) {
      throw new Error(`Empty key in --set: "${pair}".`);
    }
    fields[key] = parseFieldValue(rawValue);
  }
  return fields;
}

function parseFieldValue(raw: string): unknown {
  // Boolean
  if (raw === "true") return true;
  if (raw === "false") return false;
  // Null
  if (raw === "null") return null;
  // JSON array or object
  if ((raw.startsWith("[") && raw.endsWith("]")) || (raw.startsWith("{") && raw.endsWith("}"))) {
    try { return JSON.parse(raw); } catch { /* fall through to string */ }
  }
  // String (default)
  return raw;
}

function printEditable(editable: EditableResult): void {
  const { event, media } = editable;

  stdout.write(`Event: ${event.title ?? "(no title)"}\n`);
  stdout.write(`Poster: ${editable.poster_id}\n\n`);

  stdout.write("Event fields:\n");
  const fieldOrder: (keyof typeof event)[] = [
    "title", "description", "event_datetime", "event_datetimes",
    "venue_city", "ticketing_url", "pricing",
    "is_cancelled", "is_sold_out", "is_postponed",
    "event_type", "tags",
    "lineup_text", "description_paragraphs", "embed_urls",
  ];
  for (const key of fieldOrder) {
    const value = event[key];
    if (value === null || value === undefined) continue;
    const display = Array.isArray(value) ? JSON.stringify(value) :
      typeof value === "object" ? JSON.stringify(value) : String(value);
    // Truncate long values for readability
    const truncated = display.length > 120 ? `${display.slice(0, 117)}...` : display;
    stdout.write(`  ${key}: ${truncated}\n`);
  }

  if (event.entities?.length) {
    stdout.write("\nEntities:\n");
    for (const ent of event.entities) {
      const role = ent.event_role ? ` (${ent.event_role})` : "";
      stdout.write(`  [${ent.entity_id}] ${ent.name} — ${ent.entity_type}${role}\n`);
      if (ent.description) {
        const desc = ent.description.length > 80 ? `${ent.description.slice(0, 77)}...` : ent.description;
        stdout.write(`       ${desc}\n`);
      }
    }
  }

  if (media.length > 0) {
    stdout.write("\nMedia:\n");
    for (const item of media) {
      const primary = item.is_primary ? " [primary]" : "";
      stdout.write(`  ${item.id}  ${item.media_type}${primary}\n`);
    }
  }

  stdout.write("\nTo update, use --set:\n");
  stdout.write(`  localpulse edit ${editable.poster_id} --set title="New Title"\n`);
  stdout.write(`  localpulse edit ${editable.poster_id} --set is_sold_out=true\n`);
  stdout.write(`  localpulse edit ${editable.poster_id} --set 'tags=["techno","house"]'\n`);
  stdout.write("  Entities: managed via the webapp or API (POST/PATCH/DELETE /api/events/{id}/entities)\n");
}
