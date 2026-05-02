import { stdout } from "node:process";

import {
  hasOption,
  validateFlags,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import {
  publishDraft,
  toFrontendBaseUrl,
  type PublishDraftResult,
} from "../lib/wire";
import { emitProgress, type SuccessEnvelope } from "../lib/emit";
import {
  buildSummaryCard,
  computeEmbedCoverage,
  type DraftSummaryCard,
  type EmbedProviderCoverage,
  type PosterAuditReason,
} from "../lib/audit";
import type { AuditFinding } from "../lib/audit";
import { currentStyles, formatPublishResult, formatSummaryCard } from "../lib/render";
import { publishHelp } from "../help";
import { runCreateAndUpload } from "./_shared";

// Per-command `NextAction` vocabulary. The shared layer only guarantees
// `{action: string}` exists on failure envelopes; each command declares
// its own tight union so adding a new variant is a local change.
// `duplicate_already_published` flows through the shared classifier via
// `lib/emit/remedies.ts`.
export type PublishNextAction =
  | {
      action: "fix_poster";
      reason: PosterAuditReason;
      floor?: { bytes?: number; width?: number; height?: number };
    }
  | {
      action: "skip";
      reason: "duplicate";
      existing_resource_id: string;
      existing_url: string | null;
    }
  | { action: "fix_input"; target_field: string; charter_section?: string }
  | { action: "fix_audit" }
  | { action: "fix_auth"; command: string }
  | { action: "retry"; retry_after_seconds?: number; reason?: string }
  | { action: "ask_human"; reason: string };

/**
 * Build the `events publish --json` success envelope from the backend
 * `publishDraft` response. Two contracts are enforced here:
 *
 *   1. Lift `publishResult.status` into `publish_status` so it doesn't
 *      collide with the envelope-level `status` discriminant.
 *   2. Strip `is_duplicate` from the spread — `published_new` is the
 *      single canonical duplicate-state field on the envelope. Carrying
 *      both invites agents to branch on the wrong one.
 */
export function buildPublishSuccessEnvelope(args: {
  publishResult: PublishDraftResult;
  draftId: string;
  summary: DraftSummaryCard;
  checkWarnings: AuditFinding[];
  /** Warn-tier audit findings — never block publish, but ride along
   * on the success envelope so agents see what to follow up on. */
  advisories: AuditFinding[];
  embedCoverage: EmbedProviderCoverage[];
}): SuccessEnvelope {
  const {
    status: publishStatus,
    is_duplicate: _isDuplicate,
    ...publishRest
  } = args.publishResult;
  void _isDuplicate;
  return {
    status: "success",
    code: "published",
    draft_id: args.draftId,
    publish_status: publishStatus,
    ...publishRest,
    published_new: !args.publishResult.is_duplicate,
    summary: args.summary,
    check_warnings: args.checkWarnings,
    advisories: args.advisories,
    embed_coverage: args.embedCoverage,
  };
}

export async function runPublish(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(publishHelp());
    return;
  }
  validateFlags(parsed, "events/publish", "events publish");

  const result = await runCreateAndUpload(parsed, env, {
    commandName: "events publish",
  });
  if (!result) return;

  const jsonOutput = hasOption(parsed, "json");

  emitProgress("publishing", { draft_id: result.draftId }, {
    jsonOutput,
    humanText: "Publishing...\n",
  });
  // 409 duplicate, 5xx, auth, etc. all bubble up to the shared
  // classifier in `lib/emit`, which builds the canonical failure
  // envelope from `remedies.ts`.
  const publishResult = await publishDraft(
    result.apiUrl,
    result.token,
    result.draftId,
  );
  // Empty findings: post-publish, the event is live and `top_suggestions`
  // would be misleading. Advisories still ride on the envelope below as
  // `advisories[]`, so they're observable without duplicating into the
  // summary card.
  const summary = buildSummaryCard(result.eventData, []);
  const embedCoverage = computeEmbedCoverage(result.eventData);
  if (jsonOutput) {
    const envelope = buildPublishSuccessEnvelope({
      publishResult,
      draftId: result.draftId,
      summary,
      checkWarnings: result.checkWarnings,
      advisories: result.advisories,
      embedCoverage,
    });
    stdout.write(`${JSON.stringify(envelope)}\n`);
  } else {
    const baseUrl = toFrontendBaseUrl(result.apiUrl);
    const fullEventUrl = `${baseUrl}${publishResult.event_url}`;
    if (hasOption(parsed, "quiet")) {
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
}
