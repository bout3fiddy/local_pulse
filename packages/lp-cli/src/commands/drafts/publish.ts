import { stdout } from "node:process";

import { EXIT } from "../../docs/flags";
import {
  hasOption,
  reportDraftNotFound,
  validateFlags,
  type ResolvedEnv,
  type parseArgv,
} from "../../lib/runtime";
import {
  classifyError,
  emitError,
  emitProgress,
  type FailureEnvelope,
} from "../../lib/emit";
import { ensureAuthenticatedToken } from "../../lib/auth";
import {
  CliApiError,
  fetchDraft,
  publishDraft,
  toFrontendBaseUrl,
} from "../../lib/wire";
import {
  auditEmbedUrlLiveness,
  auditEventDraftData,
  buildSummaryCard,
  computeEmbedCoverage,
  type AuditFinding,
} from "../../lib/audit";
import {
  currentStyles,
  formatPublishResult,
  formatSummaryCard,
} from "../../lib/render";
import {
  validateEventDraftData,
  type EventDraftData,
} from "@localpulse/api-contracts";

import { draftsPublishHelp } from "../../help";
import { reportAdvisories, reportAuditFindings } from "../_shared";
import { buildPublishSuccessEnvelope } from "../publish";
import { filterKnownEventDataKeys } from "./edit";

export async function runDraftsPublish(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsPublishHelp());
    return;
  }
  validateFlags(parsed, "drafts/publish", "drafts publish");

  const draftId = parsed.positionals[0]?.trim();
  if (!draftId) {
    throw new Error(
      "Usage: localpulse drafts publish <draft_id>. Run `localpulse drafts publish --help` for details.",
    );
  }

  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = !jsonOutput && hasOption(parsed, "quiet");
  const apiUrl = env.api_url;
  const token = await ensureAuthenticatedToken(env, parsed);

  // Fetch the stored draft so we can re-run the editorial audit
  // client-side at the publish boundary. Charter rule: every
  // audit-running surface blocks. The backend trusts whatever was last
  // validated when the draft was created/edited (no re-audit on
  // publish), so a draft that drifted via an older CLI version or
  // direct DB edit could publish dirty without this gate.
  let eventData: EventDraftData;
  try {
    const draft = await fetchDraft(apiUrl, token, draftId);
    // Strip legacy/unknown top-level keys before validation, mirroring
    // `drafts edit --set`. The backend serializer passes stored
    // event_data through as-is, so a row written by an older CLI can
    // carry fields no longer in the current `.strict()` schema.
    const filtered = filterKnownEventDataKeys(
      (draft.event_data ?? {}) as Record<string, unknown>,
    );
    const validation = validateEventDraftData(filtered);
    if (!validation.ok) {
      // Fail closed: skipping the audit on a malformed draft would
      // bypass the audit-blocking contract for exactly the legacy
      // drafts this command is meant to publish. The user fixes the
      // shape via `drafts edit --set ...` first, then re-runs.
      const firstField = validation.findings[0]?.field ?? "event_data";
      const envelope: FailureEnvelope = {
        status: "failure",
        code: "schema_invalid",
        message: `Draft ${draftId} event_data fails the current schema; fix via \`localpulse drafts edit ${draftId} --set ...\` before publishing.`,
        next_action: {
          action: "fix_input",
          target_field: firstField,
          diagnostic_command: `localpulse drafts edit ${draftId}`,
        },
        exit_code: EXIT.general,
        draft_id: draftId,
        findings: validation.findings,
        stage: "read",
      };
      emitError(envelope, { jsonOutput });
      return;
    }
    eventData = validation.data!;
  } catch (err) {
    // Fetch 404 is unambiguously "draft doesn't exist" — short-circuit
    // to the dedicated human/JSON not-found block (same shape as
    // `drafts edit` / `drafts delete`).
    if (err instanceof CliApiError && err.httpStatus === 404) {
      reportDraftNotFound(draftId, { jsonOutput });
      return;
    }
    emitError(classifyError(err), { jsonOutput });
    return;
  }

  const baseAudit = auditEventDraftData(eventData);
  const livenessAudit = await auditEmbedUrlLiveness(eventData);
  const auditFindings: AuditFinding[] = [
    ...baseAudit.findings,
    ...livenessAudit.findings,
  ];
  const auditAdvisories: AuditFinding[] = [
    ...baseAudit.advisories,
    ...livenessAudit.advisories,
  ];
  if (reportAuditFindings(auditFindings, { jsonOutput }) === "block") {
    return;
  }
  reportAdvisories(auditAdvisories, { jsonOutput });

  emitProgress("publishing", { draft_id: draftId }, {
    jsonOutput,
    humanText: "Publishing...\n",
  });

  let publishResult;
  try {
    publishResult = await publishDraft(apiUrl, token, draftId);
  } catch (err) {
    // Publish-step 404 can be `draft_not_found` OR `draft_media_not_found`
    // OR generic `media_not_found` — each has a distinct backend `code`
    // and a distinct `next_action` in `lib/emit/remedies.ts`. Always
    // route through `classifyError` so the right recovery path reaches
    // the agent; never collapse to `draft_not_found` here.
    emitError(classifyError(err), { jsonOutput });
    return;
  }

  const summary = buildSummaryCard(eventData, []);
  if (jsonOutput) {
    const envelope = buildPublishSuccessEnvelope({
      publishResult,
      draftId,
      summary,
      checkWarnings: [],
      advisories: auditAdvisories,
      embedCoverage: computeEmbedCoverage(eventData),
    });
    stdout.write(`${JSON.stringify(envelope)}\n`);
    return;
  }

  const baseUrl = toFrontendBaseUrl(apiUrl);
  const fullEventUrl = `${baseUrl}${publishResult.event_url}`;
  if (quietOutput) {
    stdout.write(`${fullEventUrl}\n`);
    return;
  }
  const styles = currentStyles();
  stdout.write(
    formatPublishResult({
      posterId: publishResult.poster_id,
      fullEventUrl,
      isDuplicate: publishResult.is_duplicate,
      styles,
    }),
  );
  stdout.write(
    formatSummaryCard(summary, {
      closer: "Event is live. Refine in the web editor if anything looks off.",
    }),
  );
}
