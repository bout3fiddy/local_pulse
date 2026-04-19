import { stdout } from "node:process";

import { CHARTER_MD, CHARTER_SECTIONS, extractCharterSection } from "../docs/charter-text";
import { hasOption, readStringOption, type parseArgv } from "../lib/argv";
import { requireTokenForEnv } from "../lib/auth";
import { toFrontendBaseUrl } from "../lib/api-url";
import { fetchDrafts } from "../lib/cli-read-client";
import { DRAFT_STATUSES } from "../lib/cli-read-types";
import type { DraftListItem, DraftStatus } from "../lib/cli-read-types";
import type { ResolvedEnv } from "../lib/config";
import {
  draftsHelp,
  draftsListHelp,
  draftsCreateHelp,
  draftsGuideHelp,
  draftsLintHelp,
  draftsDeleteHelp,
} from "../help";
import { auditEventDraftData, formatAuditFindings } from "../lib/event-draft-audit";
import {
  readEventDraftDataFile,
  validateEventDraftData,
} from "@localpulse/api-contracts";
import { buildSummaryCard, formatSummaryCard } from "../lib/summary-card";
import { CliApiError, deleteDraft } from "../lib/upload-client";
import { buildAuditSummary, runCreateAndUpload } from "./_shared";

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
      "Usage: localpulse drafts <list|create|guide|lint|delete>. Run `localpulse drafts --help` for details.",
    );
  }
}

async function runDraftsList(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsListHelp());
    return;
  }

  const jsonOutput = hasOption(parsed, "json");
  const statusFilter = readStringOption(parsed, "status");

  if (statusFilter && !VALID_DRAFT_STATUSES.has(statusFilter)) {
    throw new Error(
      `\`--status\` must be \`uploading\`, \`processing\`, \`ready\`, or \`failed\`.\n  localpulse drafts list --status failed`,
    );
  }

  const apiUrl = env.api_url;
  const token = await requireTokenForEnv(env);
  const drafts = await fetchDrafts(apiUrl, token, statusFilter as DraftStatus | undefined);
  const counts = countByStatus(drafts);

  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ total: drafts.length, counts, drafts }, null, 2)}\n`);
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

async function runDraftsCreate(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsCreateHelp());
    return;
  }

  const result = await runCreateAndUpload(parsed, env, {
    commandName: "drafts create",
    auditBlocks: false,
    draftStatus: "ready",
  });
  if (!result) return;

  const jsonOutput = hasOption(parsed, "json");
  const baseUrl = toFrontendBaseUrl(result.apiUrl);
  const summary = buildSummaryCard(result.eventData, result.findings);

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        draft_id: result.draftId,
        status: "ready",
        edit_url: `${baseUrl}/publish/edit/${result.draftId}`,
        audit: buildAuditSummary({ skipped: result.auditSkipped, findings: result.findings }),
        summary,
      })}\n`,
    );
  } else {
    stdout.write(`Draft created: ${result.draftId}\n`);
    stdout.write(`Status: ready (not published)\n`);
    stdout.write(`Edit:   ${baseUrl}/publish/edit/${result.draftId}\n`);
    stdout.write(formatSummaryCard(summary));
  }
}

function runDraftsGuide(parsed: ReturnType<typeof parseArgv>): void {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsGuideHelp());
    return;
  }

  const section = readStringOption(parsed, "section");
  if (!section) {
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
  stdout.write(extracted);
  if (!extracted.endsWith("\n")) stdout.write("\n");
}

async function runDraftsLint(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsLintHelp());
    return;
  }

  const path = parsed.positionals[0];
  if (!path) {
    throw new Error(
      "Usage: localpulse drafts lint <event.json>. Reads the file (or `-` for stdin), validates the schema, and runs the quality audit offline (no network).",
    );
  }

  const jsonOutput = hasOption(parsed, "json");

  let rawPayload: unknown;
  try {
    rawPayload = await readEventDraftDataFile(path);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ ok: false, stage: "read", file: path, error: message })}\n`);
    } else {
      process.stderr.write(`Failed to read ${path}: ${message}\n`);
    }
    process.exitCode = 1;
    return;
  }

  const validation = validateEventDraftData(rawPayload);
  if (!validation.ok) {
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify({ ok: false, stage: "schema", file: path, findings: validation.findings })}\n`,
      );
    } else {
      process.stderr.write(`Event JSON failed validation: ${path}\n`);
      for (const finding of validation.findings) {
        process.stderr.write(`  ${finding.field}: ${finding.message}\n`);
      }
    }
    process.exitCode = 1;
    return;
  }

  const eventData = validation.data!;
  const audit = auditEventDraftData(eventData);
  const card = buildSummaryCard(eventData, audit.findings);

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        ok: true,
        stage: "audit",
        file: path,
        audit_pass: audit.pass,
        findings: audit.findings,
        summary: card,
      })}\n`,
    );
    return;
  }

  stdout.write(`Lint: ${path}\n`);
  stdout.write(`Schema: valid\n`);
  stdout.write(formatSummaryCard(card));
  if (audit.findings.length === 0) {
    stdout.write(`Audit: clean\n`);
    return;
  }
  stdout.write(formatAuditFindings(audit.findings));
}

async function runDraftsDelete(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsDeleteHelp());
    return;
  }

  const draftId = parsed.positionals[0];
  if (!draftId?.trim()) {
    throw new Error("Usage: localpulse drafts delete <draft_id>");
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = env.api_url;
  const token = await requireTokenForEnv(env);

  try {
    await deleteDraft(apiUrl, token, draftId);
  } catch (err) {
    if (err instanceof CliApiError) {
      const message =
        err.httpStatus === 404
          ? `Draft not found: ${draftId}`
          : err.httpStatus === 403
            ? `Not authorised to delete this draft (status ${err.httpStatus}).`
            : `Delete failed (status ${err.httpStatus}): ${err.message}`;
      if (jsonOutput) {
        stdout.write(
          `${JSON.stringify({ ok: false, draft_id: draftId, status: err.httpStatus, error: message })}\n`,
        );
      } else {
        process.stderr.write(`${message}\n`);
      }
      process.exitCode = 1;
      return;
    }
    throw err;
  }

  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ deleted: draftId, api_url: apiUrl })}\n`);
  } else {
    stdout.write(`Deleted draft ${draftId}.\n`);
  }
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
