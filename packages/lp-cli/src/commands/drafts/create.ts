import { stdout } from "node:process";

import {
  hasOption,
  validateFlags,
  type ResolvedEnv,
  type parseArgv,
} from "../../lib/runtime";
import { draftEditUrl, toFrontendBaseUrl } from "../../lib/wire";
import { draftsCreateHelp } from "../../help";
import { allAuditFindings, buildSummaryCard, computeEmbedCoverage } from "../../lib/audit";
import { currentStyles, formatDraftCreated, formatSummaryCard } from "../../lib/render";
import {
  buildAuditSummary,
  runCreateAndUpload,
  type CreateAndUploadResult,
} from "../_shared";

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
  const auditSummary = buildAuditSummary({
    findings: result.findings,
    advisories: result.advisories,
  });
  return {
    status: "success",
    code,
    created_new: createdNew,
    draft_id: result.draftId,
    draft_status: "ready",
    edit_url: draftEditUrl(baseUrl, result.draftId),
    audit: auditSummary,
    publishable:
      auditSummary.pass && result.posterFindings.length === 0,
    summary,
    check_warnings: result.checkWarnings,
    poster_findings: result.posterFindings,
    embed_coverage: computeEmbedCoverage(result.eventData),
  };
}

export async function runDraftsCreate(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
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
  const summary = buildSummaryCard(
    result.eventData,
    allAuditFindings({ findings: result.findings, advisories: result.advisories }),
  );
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
  const styles = currentStyles();
  stdout.write(
    formatDraftCreated({ draftId: result.draftId, collided: result.collided, baseUrl, styles }),
  );
  stdout.write(formatSummaryCard(summary));
}
