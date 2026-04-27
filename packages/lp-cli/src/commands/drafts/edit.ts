import { stdout } from "node:process";

import {
  computeFieldChanges,
  formatDryRunValue,
  hasOption,
  parseSetFlags,
  readStringArrayOption,
  reportDraftNotFound,
  validateFlags,
  type FieldChange,
  type ResolvedEnv,
  type parseArgv,
} from "../../lib/runtime";
import { buildDryRunEnvelope } from "../../lib/emit";
import { ensureAuthenticatedToken } from "../../lib/auth";
import {
  CliApiError,
  fetchDraft,
  patchDraft,
  toFrontendBaseUrl,
} from "../../lib/wire";
import { draftsEditHelp } from "../../help";
import {
  auditEmbedUrlLiveness,
  auditEventDraftData,
  buildSummaryCard,
  computeEmbedCoverage,
  type AuditFinding,
} from "../../lib/audit";
import { formatSummaryCard } from "../../lib/render";
import {
  DraftInputSchema,
  EVENT_DRAFT_DATA_FIELDS,
  validateEventDraftData,
  type Draft,
  type DraftInput,
  type EventDraftData,
} from "@localpulse/api-contracts";
import {
  buildAuditSummary,
  reportAuditFindings,
  type AuditSummary,
} from "../_shared";

/**
 * `drafts edit` audit summary: `skipped:true` whenever the command did not
 * run the audit on `event_data`. That covers two shapes:
 *   1. only top-level fields were edited (no merged event_data to audit), or
 *   2. the merged event_data failed schema validation so we bailed out of
 *      the audit rather than audit an invalid shape.
 *
 * Without this, the JSON output reported `audit.pass:true, findings:[]`
 * whenever no event_data audit ran — a false "clean audit" signal for
 * automation keyed off `audit.pass`.
 */
export function buildEditAuditSummary(
  mergedEventData: EventDraftData | null,
  findings: AuditFinding[],
): AuditSummary {
  // `mergedEventData === null` means the merge wasn't valid (legacy
  // strict-schema case); emit `pass: false` with an empty findings array
  // so automation reads "not clean" without claiming any specific issue.
  if (mergedEventData == null) {
    return { pass: false, findings: [] };
  }
  return buildAuditSummary({ findings });
}

/**
 * Strip keys that `EventDraftDataSchema` doesn't recognise from a stored
 * `event_data` blob before we merge in user overrides and PATCH it back.
 *
 * The backend serializer explicitly passes stored `event_data` through
 * as-is on reads (see `serializeDraftBase`), so a draft written under an
 * older schema can carry legacy fields. `EventDraftDataSchema` is
 * `.strict()`, so spreading those legacy keys into the PATCH body and
 * sending them would trip strict validation and 422 even on a simple
 * `--set title=...` edit. Dropping unknown keys client-side keeps the
 * PATCH accepted and loses only fields the current schema doesn't model.
 */
export function filterKnownEventDataKeys(
  raw: Record<string, unknown>,
): Record<string, unknown> {
  const known: Record<string, unknown> = {};
  for (const key of EVENT_DRAFT_DATA_FIELDS) {
    if (key in raw) known[key] = raw[key];
  }
  return known;
}

// Derived from the Zod schemas so the allowlists can't drift.
const DRAFT_TOP_LEVEL_FIELDS: ReadonlySet<string> = new Set(
  Object.keys(DraftInputSchema.shape).filter((k) => k !== "event_data"),
);
const EDITABLE_EVENT_DATA_FIELDS: ReadonlySet<string> = new Set(EVENT_DRAFT_DATA_FIELDS);
const ALLOWED_DRAFT_SET_FIELDS_TEXT = [
  ...DRAFT_TOP_LEVEL_FIELDS,
  ...EDITABLE_EVENT_DATA_FIELDS,
].sort().join(", ");

export function splitDraftSetFields(
  fields: Record<string, unknown>,
): { topLevel: Partial<DraftInput>; eventData: Partial<EventDraftData> } {
  const topLevel: Record<string, unknown> = {};
  const eventData: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(fields)) {
    if (DRAFT_TOP_LEVEL_FIELDS.has(key)) {
      topLevel[key] = value;
    } else if (EDITABLE_EVENT_DATA_FIELDS.has(key)) {
      eventData[key] = value;
    } else {
      throw new Error(
        `Unknown --set field: \`${key}\`. Allowed: ${ALLOWED_DRAFT_SET_FIELDS_TEXT}.`,
      );
    }
  }
  return {
    topLevel: topLevel as Partial<DraftInput>,
    eventData: eventData as Partial<EventDraftData>,
  };
}

export async function runDraftsEdit(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsEditHelp());
    return;
  }
  validateFlags(parsed, "drafts/edit", "drafts edit");

  const draftId = parsed.positionals[0];
  if (!draftId?.trim()) {
    throw new Error("Usage: localpulse drafts edit <draft_id> [--set key=value ...]");
  }

  const jsonOutput = hasOption(parsed, "json");
  const dryRun = hasOption(parsed, "dry-run");
  const apiUrl = env.api_url;
  const token = await ensureAuthenticatedToken(env, parsed);

  const setValues = readStringArrayOption(parsed, "set");

  try {
    if (!setValues || setValues.length === 0) {
      const draft = await fetchDraft(apiUrl, token, draftId);
      if (jsonOutput) {
        stdout.write(
          `${JSON.stringify({ status: "success", code: "draft_read", draft }, null, 2)}\n`,
        );
        return;
      }
      printEditableDraft(draft);
      return;
    }

    const fields = parseSetFlags(setValues);
    const { topLevel, eventData: eventDataOverrides } = splitDraftSetFields(fields);

    const body: Record<string, unknown> = { ...topLevel };
    let mergedEventData: EventDraftData | null = null;
    // Fetch the draft only when something actually needs it: the merge
    // path needs the current `event_data` to compose the patch body, and
    // the dry-run path needs the current top-level + event_data state to
    // build the diff. A pure top-level update without `--dry-run` writes
    // straight through.
    let draftBefore: Draft | null = null;
    if (Object.keys(eventDataOverrides).length > 0 || dryRun) {
      draftBefore = await fetchDraft(apiUrl, token, draftId);
    }

    if (Object.keys(eventDataOverrides).length > 0 && draftBefore) {
      const raw = (draftBefore.event_data ?? {}) as Record<string, unknown>;
      const current = filterKnownEventDataKeys(raw);
      const merged = { ...current, ...eventDataOverrides };
      body.event_data = merged;
      // If the merge is still schema-invalid, the backend PATCH will reject it;
      // skip the client-side audit/summary rather than audit an invalid shape.
      const validation = validateEventDraftData(merged);
      mergedEventData = validation.ok ? validation.data! : null;
    }

    // Audit the merged event_data before the PATCH (or before
    // reporting a dry-run). Any finding blocks both the dry-run preview
    // and the real PATCH so an agent reading `--dry-run` sees the same
    // gate they'd hit on commit. Pure top-level edits (no event_data
    // overrides) skip the audit because there's no merged shape to check.
    //
    // Liveness probes run alongside the structural audit — `drafts edit
    // --set` is documented as an audit-running surface, so a fabricated
    // `embed_urls[]` URL slipped in via `--set` must trip the same gate
    // it would on `events publish`.
    const auditFindings: AuditFinding[] = [];
    if (mergedEventData) {
      const baseAudit = auditEventDraftData(mergedEventData);
      const livenessAudit = await auditEmbedUrlLiveness(mergedEventData);
      auditFindings.push(...baseAudit.findings, ...livenessAudit.findings);
    }
    if (
      reportAuditFindings(auditFindings, { jsonOutput }) === "block"
    ) {
      return;
    }

    if (dryRun) {
      reportDryRunEdit({
        draftBefore,
        topLevel,
        eventDataOverrides,
        mergedEventData,
        auditFindings,
        jsonOutput,
      });
      return;
    }

    const patched = await patchDraft(apiUrl, token, draftId, body);

    const baseUrl = toFrontendBaseUrl(apiUrl);
    if (jsonOutput) {
      const out: Record<string, unknown> = {
        status: "success",
        code: "draft_edited",
        draft_id: patched.id,
        draft: patched,
        edit_url: `${baseUrl}/publish/edit/${patched.id}`,
        audit: buildEditAuditSummary(mergedEventData, auditFindings),
      };
      if (mergedEventData) {
        out.summary = buildSummaryCard(mergedEventData, auditFindings);
        out.embed_coverage = computeEmbedCoverage(mergedEventData);
      }
      stdout.write(`${JSON.stringify(out)}\n`);
      return;
    }

    stdout.write(`Draft updated: ${patched.id}\n`);
    stdout.write(`Status: ${patched.status ?? "(unknown)"}\n`);
    stdout.write(`Edit:   ${baseUrl}/publish/edit/${patched.id}\n`);
    if (mergedEventData) {
      stdout.write(formatSummaryCard(buildSummaryCard(mergedEventData, auditFindings)));
    }
  } catch (err) {
    if (err instanceof CliApiError && err.httpStatus === 404) {
      reportDraftNotFound(draftId, { jsonOutput });
      return;
    }
    throw err;
  }
}

function printEditableDraft(draft: Draft): void {
  const eventData = draft.event_data ?? null;
  const title = eventData?.title ?? "(no title yet)";
  stdout.write(`Draft: ${draft.id}\n`);
  stdout.write(`Title:  ${title}\n`);
  stdout.write(`Status: ${draft.status ?? "(unknown)"}\n`);
  if (draft.error_message) {
    stdout.write(`Error:  ${draft.error_message}\n`);
  }
  stdout.write("\nTop-level fields:\n");
  for (const key of ["urls", "ticket_url", "location_hint", "extra_context", "metadata"] as const) {
    const value = draft[key];
    if (value === null || value === undefined) continue;
    const display = typeof value === "object" ? JSON.stringify(value) : String(value);
    const truncated = display.length > 120 ? `${display.slice(0, 117)}...` : display;
    stdout.write(`  ${key}: ${truncated}\n`);
  }

  if (eventData) {
    stdout.write("\nEvent fields:\n");
    const fieldOrder = [
      "title", "venue_name", "venue_city", "event_type",
      "description", "description_paragraphs",
      "event_datetime_ranges", "tags", "performers",
      "lineup_text", "pricing", "embed_urls", "ticketing_url",
      "is_cancelled", "is_sold_out", "is_postponed",
      "is_music_event",
    ] as const;
    for (const key of fieldOrder) {
      const value = eventData[key];
      if (value === null || value === undefined) continue;
      if (Array.isArray(value) && value.length === 0) continue;
      const display = Array.isArray(value) || typeof value === "object"
        ? JSON.stringify(value)
        : String(value);
      const truncated = display.length > 120 ? `${display.slice(0, 117)}...` : display;
      stdout.write(`  ${key}: ${truncated}\n`);
    }
  }

  stdout.write("\nTo update, use --set:\n");
  stdout.write(`  localpulse drafts edit ${draft.id} --set title="New Title"\n`);
  stdout.write(`  localpulse drafts edit ${draft.id} --set is_sold_out=true\n`);
  stdout.write(`  localpulse drafts edit ${draft.id} --set 'tags=["techno","house"]'\n`);
  stdout.write(`  localpulse drafts edit ${draft.id} --set status=failed --set error_message="manual"\n`);
  stdout.write(`  localpulse drafts edit ${draft.id} --set 'entities=[...]'  (see --help)\n`);
}

function reportDryRunEdit(args: {
  draftBefore: Draft | null;
  topLevel: Partial<DraftInput>;
  eventDataOverrides: Partial<EventDraftData>;
  mergedEventData: EventDraftData | null;
  // Pre-audited by the caller — always empty on the dry-run success
  // path (any finding routes through `reportAuditFindings` before the
  // dry-run envelope is built). Threaded in to keep the audit summary
  // and `pass: true` derivation in one place.
  auditFindings: AuditFinding[];
  jsonOutput: boolean;
}): void {
  const {
    draftBefore,
    topLevel,
    eventDataOverrides,
    mergedEventData,
    auditFindings,
    jsonOutput,
  } = args;
  const currentTop = (draftBefore ?? {}) as unknown as Record<string, unknown>;
  const currentEventData =
    draftBefore?.event_data
      ? filterKnownEventDataKeys(draftBefore.event_data as Record<string, unknown>)
      : {};
  const topChanges = computeFieldChanges(currentTop, topLevel as Record<string, unknown>);
  const eventChanges = computeFieldChanges(
    currentEventData,
    eventDataOverrides as Record<string, unknown>,
  );
  const changes: FieldChange[] = [...topChanges, ...eventChanges];

  if (jsonOutput) {
    const payload: Record<string, unknown> = {
      changes,
      audit: buildEditAuditSummary(mergedEventData, auditFindings),
    };
    if (mergedEventData) {
      payload.embed_coverage = computeEmbedCoverage(mergedEventData);
    }
    stdout.write(`${JSON.stringify(buildDryRunEnvelope("draft", payload))}\n`);
    return;
  }

  stdout.write(`Dry run — would update draft ${draftBefore?.id ?? "(unknown)"}.\n`);
  for (const change of changes) {
    const marker = change.changed ? "*" : " ";
    stdout.write(
      `  ${marker} ${change.field}: ${formatDryRunValue(change.before)} -> ${formatDryRunValue(change.after)}\n`,
    );
  }
}
