import { stdout } from "node:process";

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
  type SuccessEnvelope,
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

import type { PublishDraftResult } from "../../lib/wire";

/**
 * Minimal `published` envelope for the rare case where the stored
 * `event_data` failed client-side schema validation but the backend
 * still accepted the publish (legacy rows pre-dating a schema reshape;
 * the backend's own validator is the source of truth). Skips the
 * summary card and embed coverage because they would crash on missing
 * fields, but keeps the same `status` / `code` / `published_new`
 * discriminants `events publish` emits so agents branch identically.
 */
export function buildDraftsPublishMinimalEnvelope(args: {
  publishResult: PublishDraftResult;
  draftId: string;
}): SuccessEnvelope {
  return {
    status: "success",
    code: "published",
    draft_id: args.draftId,
    publish_status: args.publishResult.status,
    poster_id: args.publishResult.poster_id,
    event_url: args.publishResult.event_url,
    published_new: !args.publishResult.is_duplicate,
    check_warnings: [],
    advisories: [],
  };
}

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
  let eventData: EventDraftData | null;
  try {
    const draft = await fetchDraft(apiUrl, token, draftId);
    // Legacy rows from before a schema reshape can store an event_data
    // the current `.strict()` schema rejects. Mirror `drafts edit --set`
    // and skip the client-side audit on those rather than auditing an
    // invalid shape; the backend's own validator stays the gate (422 →
    // `schema_invalid` via the shared classifier).
    const validation = validateEventDraftData(draft.event_data ?? {});
    eventData = validation.ok ? validation.data! : null;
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

  const auditFindings: AuditFinding[] = [];
  const auditAdvisories: AuditFinding[] = [];
  if (eventData) {
    const baseAudit = auditEventDraftData(eventData);
    const livenessAudit = await auditEmbedUrlLiveness(eventData);
    auditFindings.push(...baseAudit.findings, ...livenessAudit.findings);
    auditAdvisories.push(...baseAudit.advisories, ...livenessAudit.advisories);
  }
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

  if (jsonOutput) {
    // Summary card and embed coverage skip the eventData=null path —
    // both crash on missing fields. Agents can still read the canonical
    // discriminants (`status`, `code`, `published_new`, `event_url`).
    const envelope: SuccessEnvelope = eventData
      ? buildPublishSuccessEnvelope({
          publishResult,
          draftId,
          summary: buildSummaryCard(eventData, []),
          checkWarnings: [],
          advisories: auditAdvisories,
          embedCoverage: computeEmbedCoverage(eventData),
        })
      : buildDraftsPublishMinimalEnvelope({ publishResult, draftId });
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
  if (eventData) {
    stdout.write(
      formatSummaryCard(buildSummaryCard(eventData, []), {
        closer: "Event is live. Refine in the web editor if anything looks off.",
      }),
    );
  }
}
