import { stdout } from "node:process";

import {
  computeFieldChanges,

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
  draftEditUrl,
  fetchDraft,
  patchDraft,
  toFrontendBaseUrl,
} from "../../lib/wire";
import { draftsEditHelp } from "../../help";
import {
  allAuditFindings,
  auditEmbedUrlLiveness,
  auditEventDraftData,
  buildSummaryCard,
  computeEmbedCoverage,
  type AuditFinding,
} from "../../lib/audit";
import {
  formatDraftEditApplied,
  formatDraftEditDryRun,
  formatEditableDraft,
  formatSummaryCard,
  currentStyles,
} from "../../lib/render";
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
  reportAdvisories,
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
export function buildEditAuditSummary(args: {
  mergedEventData: EventDraftData | null;
  findings: AuditFinding[];
  advisories?: AuditFinding[];
}): AuditSummary {
  // `mergedEventData === null` means the merge wasn't valid (legacy
  // strict-schema case); emit `pass: false` with an empty findings array
  // so automation reads "not clean" without claiming any specific issue.
  if (args.mergedEventData == null) {
    return { pass: false, findings: [], advisories: [] };
  }
  return buildAuditSummary({
    findings: args.findings,
    advisories: args.advisories ?? [],
  });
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
      stdout.write(formatEditableDraft(draft, currentStyles()));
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
    const auditAdvisories: AuditFinding[] = [];
    if (mergedEventData) {
      const baseAudit = auditEventDraftData(mergedEventData);
      const livenessAudit = await auditEmbedUrlLiveness(mergedEventData);
      auditFindings.push(...baseAudit.findings, ...livenessAudit.findings);
      auditAdvisories.push(...baseAudit.advisories, ...livenessAudit.advisories);
    }
    if (
      reportAuditFindings(auditFindings, { jsonOutput }) === "block"
    ) {
      return;
    }
    reportAdvisories(auditAdvisories, { jsonOutput });

    if (dryRun) {
      reportDryRunEdit({
        draftBefore,
        topLevel,
        eventDataOverrides,
        mergedEventData,
        auditFindings,
        auditAdvisories,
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
        edit_url: draftEditUrl(baseUrl, patched.id),
        audit: buildEditAuditSummary({
          mergedEventData,
          findings: auditFindings,
          advisories: auditAdvisories,
        }),
      };
      if (mergedEventData) {
        out.summary = buildSummaryCard(
          mergedEventData,
          allAuditFindings({ findings: auditFindings, advisories: auditAdvisories }),
        );
        out.embed_coverage = computeEmbedCoverage(mergedEventData);
      }
      stdout.write(`${JSON.stringify(out)}\n`);
      return;
    }

    const styles = currentStyles();
    stdout.write(
      formatDraftEditApplied({ draftId: patched.id, status: patched.status, baseUrl, styles }),
    );
    if (mergedEventData) {
      stdout.write(
        formatSummaryCard(
          buildSummaryCard(
            mergedEventData,
            allAuditFindings({ findings: auditFindings, advisories: auditAdvisories }),
          ),
        ),
      );
    }
  } catch (err) {
    if (err instanceof CliApiError && err.httpStatus === 404) {
      reportDraftNotFound(draftId, { jsonOutput });
      return;
    }
    throw err;
  }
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
  /** Warn-tier findings from the same audit pass — non-blocking but
   * surfaced in the dry-run envelope so agents can preview them. */
  auditAdvisories: AuditFinding[];
  jsonOutput: boolean;
}): void {
  const {
    draftBefore,
    topLevel,
    eventDataOverrides,
    mergedEventData,
    auditFindings,
    auditAdvisories,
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
      audit: buildEditAuditSummary({
        mergedEventData,
        findings: auditFindings,
        advisories: auditAdvisories,
      }),
    };
    if (mergedEventData) {
      payload.embed_coverage = computeEmbedCoverage(mergedEventData);
    }
    stdout.write(`${JSON.stringify(buildDryRunEnvelope("draft", payload))}\n`);
    return;
  }

  stdout.write(
    formatDraftEditDryRun({
      draftId: draftBefore?.id ?? null,
      changes,
      styles: currentStyles(),
    }),
  );
}
