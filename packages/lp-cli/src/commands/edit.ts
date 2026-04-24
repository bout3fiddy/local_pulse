import { stdout } from "node:process";

import { EventPatchSchema } from "@localpulse/api-contracts";

import { hasOption, readStringArrayOption, type parseArgv } from "../lib/argv";
import { CliApiError } from "../lib/api-response";
import { ensureAuthenticatedToken } from "../lib/ensure-auth";
import {
  fetchEditable,
  patchEvent,
  replaceEventEntities,
  type ReplaceEntitiesResult,
} from "../lib/cli-read-client";
import type { EditableResult } from "../lib/cli-read-types";
import type { ResolvedEnv } from "../lib/config";
import { reportEventNotFound } from "../lib/not-found";
import { parseSetFlags } from "../lib/set-flags";
import { editHelp } from "../help";

// Derived from the Zod schema so the allowlist can't drift. `entities` is
// not on `EventPatchSchema` — it routes to `PUT /api/events/{id}/entities`.
const PATCHABLE_EVENT_FIELDS: ReadonlySet<string> = new Set(
  Object.keys(EventPatchSchema.shape),
);
const ALLOWED_EDIT_SET_FIELDS_TEXT = [
  ...PATCHABLE_EVENT_FIELDS,
  "entities",
].sort().join(", ");

interface SplitEditFields {
  readonly flat: Record<string, unknown>;
  readonly entities: unknown[] | null;
}

// Every failure in `edit` flows through the shared classifier in
// `index.ts` or through `reportEventNotFound`. No command-local
// `NextAction` vocabulary — the shared `FailureCode` taxonomy covers
// everything emitted here.

/**
 * Shape the `--json` output for `localpulse edit --set ...`. Returns
 * `undefined` when neither branch ran (nothing to print). Exported for
 * unit testing.
 */
export function formatEditJsonOutput(
  eventResult: unknown,
  replaced: ReplaceEntitiesResult | null,
): Record<string, unknown> | undefined {
  if (eventResult === undefined && !replaced) return undefined;
  const out: Record<string, unknown> = { status: "success", code: "edit_applied" };
  if (eventResult !== undefined) out.event = eventResult;
  if (replaced) out.entities = replaced;
  return out;
}

export function splitEditSetFields(
  fields: Record<string, unknown>,
): SplitEditFields {
  const flat: Record<string, unknown> = {};
  let entities: unknown[] | null = null;
  for (const [key, value] of Object.entries(fields)) {
    if (key === "entities") {
      if (!Array.isArray(value)) {
        throw new Error(
          "`--set entities=...` must be a JSON array. Example: " +
            '--set \'entities=[{"name":"Artist","entity_type":"performer",' +
            '"links":[{"type":"spotify","url":"https://open.spotify.com/artist/..."}]}]\'',
        );
      }
      entities = value;
    } else if (PATCHABLE_EVENT_FIELDS.has(key)) {
      flat[key] = value;
    } else {
      throw new Error(
        `Unknown --set field: \`${key}\`. Allowed: ${ALLOWED_EDIT_SET_FIELDS_TEXT}.`,
      );
    }
  }
  return { flat, entities };
}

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
  const token = await ensureAuthenticatedToken(env, parsed);
  const posterId = subcommand;

  // If --set is present, this is an update; otherwise show editable fields
  const setValues = readStringArrayOption(parsed, "set");

  try {
    if (setValues && setValues.length > 0) {
      const fields = parseSetFlags(setValues);
      const { flat, entities } = splitEditSetFields(fields);

      // Flat PATCH first so a bad title fails before an entities payload
      // ever reaches the DB.
      let eventResult: unknown = undefined;
      if (Object.keys(flat).length > 0) {
        eventResult = await patchEvent(apiUrl, token, posterId, flat);
      }
      let replaced: ReplaceEntitiesResult | null = null;
      if (entities) {
        replaced = await replaceEventEntities(apiUrl, token, posterId, entities);
      }

      if (jsonOutput) {
        const shaped = formatEditJsonOutput(eventResult, replaced);
        if (shaped !== undefined) {
          stdout.write(`${JSON.stringify(shaped, null, 2)}\n`);
        }
      } else {
        if (eventResult !== undefined) stdout.write("Event updated.\n");
        if (replaced) stdout.write(`Entities replaced (${replaced.count}).\n`);
      }
      return;
    }

    // Default: show editable fields
    const editable = await fetchEditable(apiUrl, token, posterId);
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify({ status: "success", code: "edit_read", ...editable }, null, 2)}\n`,
      );
      return;
    }
    printEditable(editable);
  } catch (err) {
    if (err instanceof CliApiError && err.httpStatus === 404) {
      reportEventNotFound(posterId, { jsonOutput });
      return;
    }
    throw err;
  }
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
  stdout.write(`  localpulse edit ${editable.poster_id} --set 'entities=[...]'  (atomic replace; see --help)\n`);
}
