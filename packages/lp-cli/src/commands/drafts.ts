import { stdout } from "node:process";

import { CHARTER_MD, CHARTER_SECTIONS, extractCharterSection } from "../docs/charter-text";
import { EXIT } from "../docs/flags";
import {
  computeFieldChanges,
  formatDryRunValue,
  hasOption,
  parseSetFlags,
  readStringArrayOption,
  readStringOption,
  reportDraftNotFound,
  validateFlags,
  type FieldChange,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import {
  authLoginNextAction,
  buildDryRunEnvelope,
  emitError,
  emitSchemaInvalid,
  type FailureCode,
  type FailureEnvelope,
} from "../lib/emit";
import { ensureAuthenticatedToken } from "../lib/auth";
import {
  CliApiError,
  DRAFT_STATUSES,
  deleteDraft,
  fetchDraft,
  fetchDrafts,
  patchDraft,
  toFrontendBaseUrl,
  type DraftListItem,
  type DraftStatus,
} from "../lib/wire";
import {
  draftsHelp,
  draftsListHelp,
  draftsCreateHelp,
  draftsEditHelp,
  draftsGuideHelp,
  draftsLintHelp,
  draftsDeleteHelp,
} from "../help";
import {
  auditEmbedUrlLiveness,
  auditEventDraftData,
  auditPosterContent,
  buildSummaryCard,
  computeEmbedCoverage,
  computeEventHash,
  formatAuditFindings,
  formatSummaryCard,
  readRecentPosterHashes,
  resolvePosterFile,
  type AuditFinding,
  type PosterAuditFinding,
  type PosterAuditReason,
} from "../lib/audit";
import {
  DraftInputSchema,
  EVENT_DRAFT_DATA_FIELDS,
  validateEventDraftData,
  type Draft,
  type DraftInput,
  type EventDraftData,
} from "@localpulse/api-contracts";
import {
  readEventInputFile,
  validateEventInput,
} from "../lib/schema/event-input";
import { mapInputToWire } from "../lib/wire/event-input-to-wire";
import {
  buildAuditSummary,
  reportAuditFindings,
  runCreateAndUpload,
  type AuditSummary,
  type CreateAndUploadResult,
} from "./_shared";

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

// Per-subcommand `NextAction` vocabularies. The shared layer only
// guarantees `{action: string}` on failure envelopes; each subcommand
// owns its own union.
type DraftsLintNextAction =
  | { action: "fix_input"; target_field: string; charter_section?: string }
  | { action: "fix_file"; path: string; reason: "read_error" | "parse_error" }
  | {
      action: "fix_poster";
      reason: PosterAuditReason;
      floor?: { bytes?: number; width?: number; height?: number };
    };

type DraftsDeleteNextAction =
  | {
      action: "ask_human";
      // `id_unknown` — the positional draft ID didn't match anything
      //   the user owns (mainline 404 path).
      // `usage`      — the operator passed an incompatible flag combo
      //   (rejected before the wire by argv validation).
      // `api_error`  — the server returned a non-auth, non-throttle 4xx
      //   we don't have a self-healing recipe for (400 / 422 / etc.).
      //   Bugbot-flagged: defaulting these to `id_unknown` would tell
      //   the operator their draft doesn't exist when the actual fault
      //   was a malformed request.
      reason: "id_unknown" | "usage" | "api_error";
    }
  | { action: "retry"; retry_after_seconds?: number }
  | { action: "fix_auth"; command: string }
  | { action: "skip"; reason: "already_absent" };

type DeleteOptions = {
  ifExists: boolean;
  dryRun: boolean;
  jsonOutput: boolean;
  quietOutput: boolean;
};

const DURATION_PATTERN = /^(\d+)([smhd])$/;
const DURATION_UNIT_MS: Record<string, number> = {
  s: 1_000,
  m: 60_000,
  h: 3_600_000,
  d: 86_400_000,
};

function parseOlderThan(raw: string): number {
  const match = DURATION_PATTERN.exec(raw.trim());
  if (!match) {
    throw new Error(
      `\`--older-than\` must be a duration like \`1h\`, \`24h\`, \`7d\`, or \`30m\`. Got: \`${raw}\`.`,
    );
  }
  const amount = Number(match[1]);
  const unit = match[2]!;
  return amount * DURATION_UNIT_MS[unit]!;
}

const VALID_DRAFT_STATUSES: ReadonlySet<string> = new Set<DraftStatus>(DRAFT_STATUSES);

function countByStatus(drafts: DraftListItem[]): Record<DraftStatus, number> {
  const counts: Record<DraftStatus, number> = { uploading: 0, processing: 0, ready: 0, failed: 0 };
  for (const d of drafts) counts[d.status]++;
  return counts;
}

export async function runDraftsRouter(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help") && parsed.positionals.length === 0) {
    stdout.write(draftsHelp());
    return;
  }

  const subcommand = parsed.positionals[0];
  if (subcommand === "list") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsList(parsed, env);
  } else if (subcommand === "create") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsCreate(parsed, env);
  } else if (subcommand === "edit") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsEdit(parsed, env);
  } else if (subcommand === "guide") {
    parsed.positionals = parsed.positionals.slice(1);
    runDraftsGuide(parsed);
  } else if (subcommand === "lint") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsLint(parsed);
  } else if (subcommand === "delete") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsDelete(parsed, env);
  } else {
    throw new Error(
      "Usage: localpulse drafts <list|create|edit|guide|lint|delete>. Run `localpulse drafts --help` for details.",
    );
  }
}

async function runDraftsList(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsListHelp());
    return;
  }
  validateFlags(parsed, "drafts/list", "drafts list");

  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = !jsonOutput && hasOption(parsed, "quiet");
  const statusFilter = readStringOption(parsed, "status");

  if (statusFilter && !VALID_DRAFT_STATUSES.has(statusFilter)) {
    const allowed = DRAFT_STATUSES.map((s) => `\`${s}\``).join(", ");
    throw new Error(
      `\`--status\` must be one of: ${allowed}.\n  localpulse drafts list --status failed`,
    );
  }

  const apiUrl = env.api_url;
  const token = await ensureAuthenticatedToken(env, parsed);
  const drafts = await fetchDrafts(apiUrl, token, statusFilter as DraftStatus | undefined);
  const counts = countByStatus(drafts);

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({ status: "success", code: "drafts_listed", total: drafts.length, counts, drafts }, null, 2)}\n`,
    );
    return;
  }

  if (quietOutput) {
    for (const draft of drafts) {
      stdout.write(`${draft.id}\n`);
    }
    return;
  }

  if (drafts.length === 0) {
    stdout.write("No drafts.\n");
    return;
  }

  const summary = Object.entries(counts).filter(([, n]) => n > 0).map(([s, n]) => `${n} ${s}`).join(", ");
  stdout.write(`Drafts: ${drafts.length} total (${summary})\n\n`);

  const baseUrl = toFrontendBaseUrl(apiUrl);
  for (const draft of drafts) {
    printDraftListItem(draft, baseUrl);
  }
}

/**
 * Build the `drafts create --json` success envelope. Reaches this
 * function only after the audit + poster gates have passed, so
 * `audit.pass` and `posterFindings.length === 0` always hold and
 * `publishable: true` is structurally guaranteed. Computing them
 * defensively keeps the envelope shape stable and the predicate
 * testable in isolation.
 */
export function buildDraftsCreateSuccessEnvelope(args: {
  result: CreateAndUploadResult;
  code: "draft_created" | "draft_reused";
  createdNew: boolean;
  baseUrl: string;
  summary: ReturnType<typeof buildSummaryCard>;
}): Record<string, unknown> {
  const { result, code, createdNew, baseUrl, summary } = args;
  const auditSummary = buildAuditSummary({ findings: result.findings });
  return {
    status: "success",
    code,
    created_new: createdNew,
    draft_id: result.draftId,
    draft_status: "ready",
    edit_url: `${baseUrl}/publish/edit/${result.draftId}`,
    audit: auditSummary,
    publishable:
      auditSummary.pass && result.posterFindings.length === 0,
    summary,
    check_warnings: result.checkWarnings,
    poster_findings: result.posterFindings,
    embed_coverage: computeEmbedCoverage(result.eventData),
  };
}

async function runDraftsCreate(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsCreateHelp());
    return;
  }
  validateFlags(parsed, "drafts/create", "drafts create");

  const result = await runCreateAndUpload(parsed, env, {
    commandName: "drafts create",
    draftStatus: "ready",
  });
  if (!result) return;

  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = !jsonOutput && hasOption(parsed, "quiet");
  const baseUrl = toFrontendBaseUrl(result.apiUrl);
  const summary = buildSummaryCard(result.eventData, result.findings);
  // Backend dedupe via `(user_email, primary_poster_sha256)` partial
  // unique index — `collided` means we reused, not created.
  const code = result.collided ? "draft_reused" : "draft_created";
  const createdNew = !result.collided;

  if (jsonOutput) {
    const envelope = buildDraftsCreateSuccessEnvelope({
      result,
      code,
      createdNew,
      baseUrl,
      summary,
    });
    stdout.write(`${JSON.stringify(envelope)}\n`);
    return;
  }
  if (quietOutput) {
    stdout.write(`${result.draftId}\n`);
    return;
  }
  stdout.write(
    result.collided
      ? `Draft reused: ${result.draftId} (existing match by poster hash)\n`
      : `Draft created: ${result.draftId}\n`,
  );
  stdout.write(`Status: ready (not published)\n`);
  stdout.write(`Edit:   ${baseUrl}/publish/edit/${result.draftId}\n`);
  stdout.write(formatSummaryCard(summary));
}

function emitGuideEnvelope(payload: Record<string, unknown>): void {
  stdout.write(
    `${JSON.stringify(
      { status: "success", code: "guide_emitted", format: "markdown", ...payload },
      null,
      2,
    )}\n`,
  );
}

function runDraftsGuide(parsed: ReturnType<typeof parseArgv>): void {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsGuideHelp());
    return;
  }
  validateFlags(parsed, "drafts/guide", "drafts guide");

  const jsonOutput = hasOption(parsed, "json");
  const section = readStringOption(parsed, "section");

  if (!section) {
    if (jsonOutput) {
      const sections = CHARTER_SECTIONS.map(({ id, label }) => ({
        id,
        label,
        body: extractCharterSection(id) ?? "",
      }));
      emitGuideEnvelope({ sections });
      return;
    }
    stdout.write(CHARTER_MD);
    if (!CHARTER_MD.endsWith("\n")) stdout.write("\n");
    return;
  }

  const extracted = extractCharterSection(section);
  if (!extracted) {
    const available = CHARTER_SECTIONS.map((s) => s.id).join(", ");
    throw new Error(
      `Unknown guide section: \`${section}\`. Available: ${available}. Run \`localpulse drafts guide\` for the full charter.`,
    );
  }
  if (jsonOutput) {
    // `extracted` is non-null, so the heading matched a CHARTER_SECTIONS entry
    // under the same `name.trim().toLowerCase()` normalization both sides use.
    const normalized = section.trim().toLowerCase();
    const meta = CHARTER_SECTIONS.find((s) => s.id === normalized)!;
    emitGuideEnvelope({ section: { id: meta.id, label: meta.label, body: extracted } });
    return;
  }
  stdout.write(extracted);
  if (!extracted.endsWith("\n")) stdout.write("\n");
}

async function runDraftsLint(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsLintHelp());
    return;
  }
  validateFlags(parsed, "drafts/lint", "drafts lint");

  const path = parsed.positionals[0];
  if (!path) {
    throw new Error(
      "Usage: localpulse drafts lint <event.json>. Reads the file (or `-` for stdin), validates the schema, and runs the quality audit offline (no network).",
    );
  }

  const jsonOutput = hasOption(parsed, "json");

  let rawPayload: unknown;
  try {
    rawPayload = await readEventInputFile(path);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    const next_action: DraftsLintNextAction = {
      action: "fix_file",
      path,
      reason: "read_error",
    };
    const envelope: FailureEnvelope = {
      status: "failure",
      code: "schema_invalid",
      message: `Failed to read ${path}: ${message}`,
      next_action,
      exit_code: EXIT.general,
      file: path,
      stage: "read",
      error: message,
    };
    emitError(envelope, {
      jsonOutput,
      humanText: `Failed to read ${path}: ${message}\n`,
    });
    return;
  }

  // Lint runs the WP-02 three-slot input schema first (slot shape +
  // sentence caps) and then the wire-shape audit on the mapped payload.
  // Either layer can surface findings; both pass through the same
  // `schema_invalid` / audit envelopes.
  const inputValidation = validateEventInput(rawPayload);
  if (!inputValidation.ok) {
    emitSchemaInvalid({
      file: path,
      findings: inputValidation.findings,
      jsonOutput,
    });
    return;
  }

  const eventData = mapInputToWire(inputValidation.data!);
  const wireValidation = validateEventDraftData(eventData);
  if (!wireValidation.ok) {
    emitSchemaInvalid({
      file: path,
      findings: wireValidation.findings,
      jsonOutput,
    });
    return;
  }
  const baseAudit = auditEventDraftData(eventData);
  // Liveness probes run unconditionally — there is no `--check-links`
  // opt-in (every audit-running surface gates uniformly). Tests mock
  // `globalThis.fetch` to keep the lint suite hermetic; the published
  // CLI always reaches the network.
  const livenessAudit = await auditEmbedUrlLiveness(eventData);
  const allFindings = [...baseAudit.findings, ...livenessAudit.findings];

  // Optional poster-content audit: `--poster <path>` runs the same
  // structural gate that `publish` / `drafts create` apply, offline. No
  // network — the session-reuse vector reads the local recent-hash log
  // (still a no-op if the log is missing). Pass `eventHash` so a retry
  // of the same `event.json` + poster matches the prior log entry and
  // does not surface a spurious `session_reuse` finding here that the
  // equivalent `events publish` would NOT block.
  const posterPath = readStringOption(parsed, "poster");
  let posterFindings: PosterAuditFinding[] = [];
  let posterDominantReason: PosterAuditReason | null = null;
  let posterFloor: { bytes?: number; width?: number; height?: number } | null = null;
  if (posterPath) {
    try {
      const resolved = await resolvePosterFile(posterPath, true);
      const recentHashes = await readRecentPosterHashes();
      const eventHash = computeEventHash(eventData);
      const posterAudit = await auditPosterContent([resolved], {
        recentHashes,
        eventHash,
      });
      posterFindings = posterAudit.findings;
      posterDominantReason = posterAudit.dominantReason ?? null;
      posterFloor = posterAudit.floor ?? null;
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      const next_action: DraftsLintNextAction = {
        action: "fix_file",
        path: posterPath,
        reason: "read_error",
      };
      const envelope: FailureEnvelope = {
        status: "failure",
        code: "schema_invalid",
        message: `Failed to read poster ${posterPath}: ${message}`,
        next_action,
        exit_code: EXIT.general,
        file: posterPath,
        stage: "read",
        error: message,
      };
      emitError(envelope, {
        jsonOutput,
        humanText: `Failed to read poster ${posterPath}: ${message}\n`,
      });
      return;
    }
  }
  const pass = baseAudit.pass && livenessAudit.pass && posterFindings.length === 0;
  const card = buildSummaryCard(eventData, allFindings);
  const embedCoverage = computeEmbedCoverage(eventData);

  if (jsonOutput) {
    if (pass) {
      stdout.write(
        `${JSON.stringify({
          status: "success",
          code: "lint_clean",
          stage: "audit",
          file: path,
          audit_pass: true,
          findings: [],
          poster_findings: [],
          summary: card,
          embed_coverage: embedCoverage,
        })}\n`,
      );
      return;
    }
    // WP-05 / agent contract: `drafts lint` is a check command. When
    // findings exist it must emit `status: "failure"` and exit non-zero
    // so agents can dispatch on the exit code without parsing the JSON
    // body. Mirrors eslint / prettier / mypy.
    //
    // `code` and `next_action` agree on the failure surface so an agent
    // dispatching on `code` (without reading `next_action`) reaches the
    // right fix. Editorial / liveness findings → `audit_blocking` +
    // `fix_input`; poster-only findings → `poster_slop` + `fix_poster`
    // (the same pair `_shared.reportPosterAudit` uses for `events
    // publish`). Bugbot-flagged: emitting `audit_blocking` while
    // `next_action` already pointed at `fix_poster` told agents to fix
    // the JSON when only the poster file was actually wrong.
    const firstFinding = allFindings[0];
    const isPosterOnly = !firstFinding && posterFindings.length > 0;
    const next_action: DraftsLintNextAction = firstFinding
      ? { action: "fix_input", target_field: firstFinding.field }
      : {
          action: "fix_poster",
          reason: posterDominantReason ?? "too_small",
          ...(posterFloor ? { floor: posterFloor } : {}),
        };
    const envelope: FailureEnvelope = {
      status: "failure",
      code: isPosterOnly ? "poster_slop" : "audit_blocking",
      message: isPosterOnly
        ? `Lint blocked on poster: ${posterFindings.length} finding${posterFindings.length === 1 ? "" : "s"}.`
        : `Lint blocked: ${allFindings.length + posterFindings.length} finding${allFindings.length + posterFindings.length === 1 ? "" : "s"}.`,
      next_action,
      exit_code: EXIT.general,
      file: path,
      audit_pass: false,
      findings: allFindings,
      poster_findings: posterFindings,
      summary: card,
      embed_coverage: embedCoverage,
    };
    emitError(envelope, { jsonOutput: true });
    return;
  }

  stdout.write(`Lint: ${path}\n`);
  stdout.write(`Schema: valid\n`);
  stdout.write(formatSummaryCard(card));
  if (posterFindings.length > 0) {
    stdout.write(`Poster content findings (lint blocking):\n`);
    for (const f of posterFindings) {
      stdout.write(`  [${f.vector}] ${f.file}: ${f.message}\n`);
      stdout.write(`    -> ${f.action}\n`);
    }
  }
  if (pass) {
    stdout.write(`Audit: clean (liveness probes passed)\n`);
    return;
  }
  if (allFindings.length > 0) {
    stdout.write(formatAuditFindings(allFindings));
  }
  // Non-zero exit on findings so the human-text path matches the JSON
  // path (and matches every other linter on the planet).
  process.exitCode = EXIT.general;
}

async function runDraftsDelete(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsDeleteHelp());
    return;
  }
  validateFlags(parsed, "drafts/delete", "drafts delete");

  const draftId = parsed.positionals[0]?.trim() || undefined;
  const statusFilter = readStringOption(parsed, "status");
  const olderThanRaw = readStringOption(parsed, "older-than");
  const ifExists = hasOption(parsed, "if-exists");
  const dryRun = hasOption(parsed, "dry-run");
  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = !jsonOutput && hasOption(parsed, "quiet");

  if (draftId && statusFilter) {
    throw new Error(
      "Pass either <draft_id> or `--status <s>`, not both. The positional ID names a specific draft; `--status` selects a batch.",
    );
  }
  if (olderThanRaw && !statusFilter) {
    throw new Error(
      "`--older-than` requires `--status`. Combine them, e.g. `localpulse drafts delete --status failed --older-than 24h`.",
    );
  }
  if (!draftId && !statusFilter) {
    throw new Error(
      "Usage: localpulse drafts delete <draft_id> | --status <uploading|processing|ready|failed> [--older-than <duration>] [--if-exists] [--dry-run]",
    );
  }
  if (statusFilter && !VALID_DRAFT_STATUSES.has(statusFilter)) {
    const allowed = DRAFT_STATUSES.map((s) => `\`${s}\``).join(", ");
    throw new Error(`\`--status\` must be one of: ${allowed}.`);
  }

  const apiUrl = env.api_url;
  const token = await ensureAuthenticatedToken(env, parsed);

  if (statusFilter) {
    await runDraftsBatchDelete(apiUrl, token, {
      status: statusFilter as DraftStatus,
      olderThanRaw,
      ifExists,
      dryRun,
      jsonOutput,
      quietOutput,
    });
    return;
  }

  await runDraftsSingleDelete(apiUrl, token, draftId!, {
    ifExists,
    dryRun,
    jsonOutput,
    quietOutput,
  });
}

async function runDraftsSingleDelete(
  apiUrl: string,
  token: string,
  draftId: string,
  opts: DeleteOptions,
): Promise<void> {
  const { ifExists, dryRun, jsonOutput, quietOutput } = opts;

  if (dryRun) {
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify(
          buildDryRunEnvelope("drafts.delete", { would_delete: [{ id: draftId }] }),
        )}\n`,
      );
    } else if (quietOutput) {
      stdout.write(`${draftId}\n`);
    } else {
      stdout.write(`Dry run — would delete draft ${draftId}.\n`);
    }
    return;
  }

  try {
    await deleteDraft(apiUrl, token, draftId);
  } catch (err) {
    if (err instanceof CliApiError) {
      if (err.httpStatus === 404) {
        if (ifExists) {
          emitDraftAlreadyAbsent(draftId, { jsonOutput, quietOutput });
          return;
        }
        reportDraftNotFound(draftId, { jsonOutput });
        return;
      }
      emitDeleteApiError(err, draftId, jsonOutput);
      return;
    }
    throw err;
  }

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({ status: "success", code: "draft_deleted", deleted: draftId, api_url: apiUrl })}\n`,
    );
  } else if (quietOutput) {
    stdout.write(`${draftId}\n`);
  } else {
    stdout.write(`Deleted draft ${draftId}.\n`);
  }
}

async function runDraftsBatchDelete(
  apiUrl: string,
  token: string,
  opts: DeleteOptions & { status: DraftStatus; olderThanRaw?: string },
): Promise<void> {
  // `ifExists` is the single-delete tolerance toggle; batch mode below
  // absorbs 404s unconditionally because the selector phrasing makes
  // "already absent" indistinguishable from "we just deleted it."
  const { status, olderThanRaw, dryRun, jsonOutput, quietOutput } = opts;
  const olderThanMs = olderThanRaw ? parseOlderThan(olderThanRaw) : null;
  const cutoff = olderThanMs !== null ? Date.now() - olderThanMs : null;

  const candidates = await fetchDrafts(apiUrl, token, status);
  const selected = cutoff === null
    ? candidates
    : candidates.filter((d) => Date.parse(d.updated_at) <= cutoff);

  const targets = selected.map((d) => ({
    id: d.id,
    status: d.status,
    title: d.metadata?.event_title ?? null,
    updated_at: d.updated_at,
  }));

  if (dryRun) {
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify(
          buildDryRunEnvelope("drafts.delete", {
            selector: { status, ...(olderThanRaw ? { older_than: olderThanRaw } : {}) },
            would_delete: targets,
          }),
        )}\n`,
      );
    } else if (quietOutput) {
      for (const t of targets) stdout.write(`${t.id}\n`);
    } else {
      stdout.write(
        `Dry run — would delete ${targets.length} draft${targets.length === 1 ? "" : "s"} matching status=${status}${olderThanRaw ? `, older-than=${olderThanRaw}` : ""}.\n`,
      );
      for (const t of targets) {
        stdout.write(`  ${t.id}  ${t.updated_at}  ${t.title ? `"${t.title}"` : ""}\n`);
      }
    }
    return;
  }

  const deleted: string[] = [];
  const skipped: Array<{ id: string; reason: "already_absent" }> = [];
  for (const target of targets) {
    try {
      await deleteDraft(apiUrl, token, target.id);
      deleted.push(target.id);
    } catch (err) {
      if (err instanceof CliApiError && err.httpStatus === 404) {
        // Batch semantics: a 404 between the candidate fetch and the
        // delete call means another caller already removed the draft
        // (concurrent tooling, a previous run that bailed mid-batch,
        // …). The selector intent — "delete all drafts matching X" —
        // is satisfied either way; skip and keep going so the
        // partial-state summary still reports `deleted` and `skipped`
        // counts. Returning here would abandon remaining targets and
        // hide the rows that were already deleted by this run.
        skipped.push({ id: target.id, reason: "already_absent" });
        continue;
      }
      if (err instanceof CliApiError) {
        // Mid-batch failure on a non-404 response (transient 5xx,
        // expired token, throttle, …). Bail the batch but surface what
        // we already deleted/skipped so a caller (human or agent) can
        // resume without double-processing rows. Bugbot-flagged: the
        // older `emitDeleteApiError` + `return` path discarded
        // `deleted[]` / `skipped[]` and an agent retry would replay
        // already-removed IDs.
        emitBatchDeletePartialFailure({
          err,
          failedAt: target.id,
          deleted,
          skipped,
          selector: {
            status,
            ...(olderThanRaw ? { older_than: olderThanRaw } : {}),
          },
          jsonOutput,
          quietOutput,
        });
        return;
      }
      throw err;
    }
  }

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        status: "success",
        code: "drafts_batch_deleted",
        selector: { status, ...(olderThanRaw ? { older_than: olderThanRaw } : {}) },
        deleted,
        skipped,
        deleted_count: deleted.length,
        skipped_count: skipped.length,
      })}\n`,
    );
    return;
  }
  if (quietOutput) {
    for (const id of deleted) stdout.write(`${id}\n`);
    return;
  }
  stdout.write(
    `Deleted ${deleted.length} draft${deleted.length === 1 ? "" : "s"} matching status=${status}${olderThanRaw ? `, older-than=${olderThanRaw}` : ""}.\n`,
  );
  if (skipped.length > 0) {
    stdout.write(`Skipped ${skipped.length} (already absent).\n`);
  }
}

function emitDraftAlreadyAbsent(
  draftId: string,
  opts: Pick<DeleteOptions, "jsonOutput" | "quietOutput">,
): void {
  const { jsonOutput, quietOutput } = opts;
  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        status: "success",
        code: "draft_already_absent",
        draft_id: draftId,
        next_action: { action: "skip", reason: "already_absent" },
      })}\n`,
    );
    return;
  }
  if (quietOutput) {
    stdout.write(`${draftId}\n`);
    return;
  }
  stdout.write(`Draft ${draftId} already absent (no-op).\n`);
}

/**
 * Mid-batch failure envelope for `drafts delete --status=...`. Carries
 * the partial `deleted` / `skipped` accumulator so a caller resuming
 * after a transient 5xx / 401 / 429 can replay only what's missing.
 *
 * Reuses `emitDeleteApiError`'s `next_action` mapping (auth → fix_auth,
 * server/throttle → retry, other → ask_human) so the resume hint
 * matches the underlying failure class.
 */
function emitBatchDeletePartialFailure(args: {
  err: CliApiError;
  failedAt: string;
  deleted: string[];
  skipped: Array<{ id: string; reason: "already_absent" }>;
  selector: Record<string, unknown>;
  jsonOutput: boolean;
  quietOutput: boolean;
}): void {
  const { err, failedAt, deleted, skipped, selector, jsonOutput, quietOutput } = args;
  const { code, exitCode, next_action } = classifyDeleteError(err);
  const envelope: FailureEnvelope = {
    status: "failure",
    code,
    message: `Batch delete halted at draft ${failedAt} (status ${err.httpStatus}): ${err.message}. ${deleted.length} already deleted, ${skipped.length} skipped.`,
    next_action,
    exit_code: exitCode,
    http_status: err.httpStatus,
    failed_at: failedAt,
    selector,
    deleted,
    skipped,
    deleted_count: deleted.length,
    skipped_count: skipped.length,
  };
  emitError(envelope, { jsonOutput });
  if (!jsonOutput && quietOutput) {
    // `--quiet` mode echoes the IDs that DID succeed even on failure
    // so a `xargs`-style caller can mark them done.
    for (const id of deleted) stdout.write(`${id}\n`);
  }
}

/** Tuple-builder for delete-error envelopes — keeps `code` and
 *  `next_action` in sync so an agent branching on `code` (without
 *  reading `http_status`) reaches the right self-healing path. */
export function classifyDeleteError(err: CliApiError): {
  code: FailureCode;
  exitCode: number;
  next_action: DraftsDeleteNextAction;
} {
  const status = err.httpStatus;
  if (status >= 500) {
    return {
      code: "server_error_5xx",
      exitCode: EXIT.server,
      next_action: { action: "retry", retry_after_seconds: 30 },
    };
  }
  if (status === 401 || status === 403) {
    // 401/403 reaches us only after `ensureAuthenticatedToken` ran, so
    // a token was present and the server rejected it (expired /
    // revoked). The shared taxonomy reserves `auth_required` for the
    // "no token" case and uses `auth_token_invalid` for "token present
    // but rejected mid-operation" — match that so an agent dispatching
    // on `code` reaches the same recovery branch regardless of which
    // command surfaced the failure. Reuse `authLoginNextAction()` so
    // `next_action.command` stays identical across `auth status`,
    // `events publish`, and `drafts delete`.
    return {
      code: "auth_token_invalid",
      exitCode: EXIT.auth,
      next_action: authLoginNextAction() as DraftsDeleteNextAction,
    };
  }
  if (status === 429) {
    return {
      code: "rate_limited_429",
      exitCode: EXIT.general,
      next_action: { action: "retry", retry_after_seconds: 30 },
    };
  }
  return {
    code: "api_error_other",
    exitCode: EXIT.general,
    // 400 / 422 / other generic 4xx — the request itself was rejected
    // (malformed body, validation failure, …) and we don't have a
    // self-healing recipe. Reach for an operator instead of claiming
    // the draft ID is unknown.
    next_action: { action: "ask_human", reason: "api_error" },
  };
}

function emitDeleteApiError(err: CliApiError, draftId: string, jsonOutput: boolean): void {
  const { code, exitCode, next_action } = classifyDeleteError(err);
  const envelope: FailureEnvelope = {
    status: "failure",
    code,
    message: `Delete failed (status ${err.httpStatus}): ${err.message}`,
    next_action,
    exit_code: exitCode,
    http_status: err.httpStatus,
    draft_id: draftId,
  };
  emitError(envelope, { jsonOutput });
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

async function runDraftsEdit(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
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

function printDraftListItem(draft: DraftListItem, baseUrl: string): void {
  const title = draft.metadata?.event_title ? `"${draft.metadata.event_title}"` : "";
  const status = draft.status.padEnd(10);
  stdout.write(`${draft.id}  ${status}  ${draft.updated_at}  ${title}\n`);
  if (draft.status === "failed" && draft.error_message) {
    stdout.write(`  Error: ${draft.error_message}\n`);
  }
  stdout.write(`  ${baseUrl}/publish/edit/${draft.id}\n`);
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
