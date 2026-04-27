import { stdout } from "node:process";

import { EventPatchSchema } from "@localpulse/api-contracts";

import {
  computeFieldChanges,
  getColorEnabled,
  hasOption,
  parseSetFlags,
  readStringArrayOption,
  reportEventNotFound,
  validateFlags,
  type FieldChange,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import {
  CliApiError,
  fetchEditable,
  patchEvent,
  replaceEventEntities,
  type EditableResult,
  type ReplaceEntitiesResult,
} from "../lib/wire";
import { buildDryRunEnvelope } from "../lib/emit";
import { ensureAuthenticatedToken } from "../lib/auth";
import {
  formatDryRunEventEdit,
  formatEditableEvent,
  formatEventEditApplied,
  makeStyles,
} from "../lib/render";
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
 * Shape the `--json` output for `localpulse events edit --set ...`. Returns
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
  validateFlags(parsed, "events/edit", "events edit");

  const subcommand = parsed.positionals[0];

  if (!subcommand) {
    throw new Error("Usage: localpulse events edit <poster_id> [options]. Run `localpulse events edit --help` for details.");
  }

  const jsonOutput = hasOption(parsed, "json");
  const dryRun = hasOption(parsed, "dry-run");
  const apiUrl = env.api_url;
  const posterId = subcommand;

  // If --set is present, this is an update; otherwise show editable fields
  const setValues = readStringArrayOption(parsed, "set");

  // `--dry-run` only models the update path. Without `--set` the
  // command is a read, and silently honoring/ignoring the flag invites
  // the agent to assume nothing was committed when in fact a real
  // `fetchEditable` ran. Reject the combination as a usage error.
  if (dryRun && (!setValues || setValues.length === 0)) {
    throw new Error(
      "`--dry-run` requires `--set <field=value>` (it models the update path; without `--set` there is nothing to dry-run). Run `localpulse events edit <poster_id>` for a read.",
    );
  }

  const token = await ensureAuthenticatedToken(env, parsed);

  try {
    if (setValues && setValues.length > 0) {
      const fields = parseSetFlags(setValues);
      const { flat, entities } = splitEditSetFields(fields);

      if (dryRun) {
        const editable = await fetchEditable(apiUrl, token, posterId);
        reportDryRunEventEdit({ editable, flat, entities, jsonOutput });
        return;
      }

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
        stdout.write(
          formatEventEditApplied({ eventResult, replaced, styles: makeStyles(getColorEnabled()) }),
        );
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
    stdout.write(formatEditableEvent(editable, makeStyles(getColorEnabled())));
  } catch (err) {
    if (err instanceof CliApiError && err.httpStatus === 404) {
      reportEventNotFound(posterId, { jsonOutput });
      return;
    }
    throw err;
  }
}

function reportDryRunEventEdit(args: {
  editable: EditableResult;
  flat: Record<string, unknown>;
  entities: unknown[] | null;
  jsonOutput: boolean;
}): void {
  const { editable, flat, entities, jsonOutput } = args;
  const currentEvent = editable.event as unknown as Record<string, unknown>;
  const flatChanges = computeFieldChanges(currentEvent, flat);
  const changes: FieldChange[] = [...flatChanges];
  if (entities) {
    changes.push({
      field: "entities",
      before: editable.event.entities ?? [],
      after: entities,
      changed: true,
    });
  }

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify(
        buildDryRunEnvelope("event", { poster_id: editable.poster_id, changes }),
        null,
        2,
      )}\n`,
    );
    return;
  }

  stdout.write(
    formatDryRunEventEdit({
      posterId: editable.poster_id,
      changes,
      styles: makeStyles(getColorEnabled()),
    }),
  );
}
