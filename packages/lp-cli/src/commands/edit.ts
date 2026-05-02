import { stdout } from "node:process";

import { EventPatchSchema } from "@localpulse/api-contracts";
import type { ZodIssue } from "zod";

import {
  computeFieldChanges,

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
import { buildDryRunEnvelope, emitSchemaInvalid } from "../lib/emit";
import { ensureAuthenticatedToken } from "../lib/auth";
import {
  formatDryRunEventEdit,
  formatEventEditApplied,
  currentStyles,
} from "../lib/render";
import { editHelp } from "../help";

const REQUIRES_SET_HINT =
  "`events edit` requires at least one `--set key=value`. To view event details, run `localpulse events show <poster_id>`.";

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

export type EditPersistenceCode = "edit_applied" | "edit_partial" | "edit_noop";

export interface EditPersistence {
  readonly code: EditPersistenceCode;
  readonly fields_unchanged?: readonly string[];
}

/**
 * `--set` --json envelope. `code` reflects the observed before/after
 * persistence outcome; `edit_applied` is fabricated only when no
 * `before` snapshot was taken (legacy / dry-run paths).
 */
export function formatEditJsonOutput(args: {
  eventResult: unknown;
  replaced: ReplaceEntitiesResult | null;
  persistence?: EditPersistence;
}): Record<string, unknown> | undefined {
  const { eventResult, replaced, persistence } = args;
  if (eventResult === undefined && !replaced) return undefined;
  const code = persistence?.code ?? "edit_applied";
  const out: Record<string, unknown> = { status: "success", code };
  if (persistence?.fields_unchanged && persistence.fields_unchanged.length > 0) {
    out.fields_unchanged = persistence.fields_unchanged;
  }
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
    throw new Error(
      "Usage: localpulse events edit <poster_id> --set key=value [--set key=value ...]. Run `localpulse events edit --help` for details, or `localpulse events show <poster_id>` to view current fields.",
    );
  }

  const jsonOutput = hasOption(parsed, "json");
  const dryRun = hasOption(parsed, "dry-run");
  const apiUrl = env.api_url;
  const posterId = subcommand;

  const setValues = readStringArrayOption(parsed, "set");
  if (!setValues || setValues.length === 0) {
    throw new Error(REQUIRES_SET_HINT);
  }

  const token = await ensureAuthenticatedToken(env, parsed);

  try {
    const fields = parseSetFlags(setValues);
    const { flat, entities } = splitEditSetFields(fields);

    if (dryRun) {
      // Run the same Zod validator the backend runs on the real PATCH
      // so dry-run failure modes match real-edit failure modes for the
      // schema-validation surface. Constraint-violation 5xx-class
      // divergences still slip through (only the real DB sees those).
      if (Object.keys(flat).length > 0) {
        const flatValidation = EventPatchSchema.safeParse(flat);
        if (!flatValidation.success) {
          emitSchemaInvalid({
            file: `events edit ${posterId}`,
            findings: zodIssuesToFindings(flatValidation.error.issues),
            jsonOutput,
          });
          return;
        }
      }
      const editable = await fetchEditable(apiUrl, token, posterId);
      reportDryRunEventEdit({ editable, flat, entities, jsonOutput });
      return;
    }

    // Pre-write snapshot is best-effort: a transient read-path
    // failure must not abort a perfectly healthy write. When the
    // snapshot fails, we lose the persistence-verification signal and
    // fall back to a fabricated `edit_applied` (the legacy envelope).
    let editableBefore: EditableResult | null = null;
    try {
      editableBefore = await fetchEditable(apiUrl, token, posterId);
    } catch {
      // Swallow — let the writes proceed.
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

    // Post-write snapshot is also best-effort: the patch already
    // committed, so a transient GET failure must not flip the command
    // to a failure exit.
    let persistence: EditPersistence = { code: "edit_applied" };
    if (editableBefore) {
      try {
        const editableAfter = await fetchEditable(apiUrl, token, posterId);
        persistence = derivePersistenceCode({
          before: editableBefore,
          after: editableAfter,
          flat,
          entities,
        });
      } catch {
        // Swallow — the writes succeeded; we just can't observe persistence.
      }
    }

    if (jsonOutput) {
      const shaped = formatEditJsonOutput({ eventResult, replaced, persistence });
      if (shaped !== undefined) {
        stdout.write(`${JSON.stringify(shaped, null, 2)}\n`);
      }
    } else {
      stdout.write(
        formatEventEditApplied({
          eventResult,
          replaced,
          persistence,
          styles: currentStyles(),
        }),
      );
    }
  } catch (err) {
    if (err instanceof CliApiError && err.httpStatus === 404) {
      reportEventNotFound(posterId, { jsonOutput });
      return;
    }
    throw err;
  }
}

/**
 * Observational diff over before/after editable snapshots: edit_noop
 * when no requested field changed, edit_partial when some changed,
 * edit_applied when all changed.
 */
export function derivePersistenceCode(args: {
  before: EditableResult;
  after: EditableResult;
  flat: Record<string, unknown>;
  entities: unknown[] | null;
}): EditPersistence {
  const { before, after, flat, entities } = args;
  const beforeEvent = before.event as unknown as Record<string, unknown>;
  const afterEvent = after.event as unknown as Record<string, unknown>;
  const overrides: Record<string, unknown> = {};
  for (const key of Object.keys(flat)) overrides[key] = afterEvent[key] ?? null;
  if (entities) overrides.entities = after.event.entities ?? null;

  const baseline: Record<string, unknown> = {};
  for (const key of Object.keys(overrides)) {
    baseline[key] =
      key === "entities" ? before.event.entities ?? null : beforeEvent[key] ?? null;
  }

  const requested = computeFieldChanges(baseline, overrides);
  if (requested.length === 0) return { code: "edit_applied" };

  const unchanged = requested.filter((r) => !r.changed).map((r) => r.field);
  const changedCount = requested.length - unchanged.length;
  if (changedCount === 0) return { code: "edit_noop", fields_unchanged: unchanged };
  if (unchanged.length > 0) return { code: "edit_partial", fields_unchanged: unchanged };
  return { code: "edit_applied" };
}

function zodIssuesToFindings(
  issues: readonly ZodIssue[],
): Array<{ field: string; message: string }> {
  return issues.map((issue) => {
    let field = "";
    for (const seg of issue.path) {
      if (typeof seg === "number") {
        field += `[${seg}]`;
      } else {
        field = field ? `${field}.${seg}` : seg;
      }
    }
    return { field: field || "(root)", message: issue.message };
  });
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
      styles: currentStyles(),
    }),
  );
}
