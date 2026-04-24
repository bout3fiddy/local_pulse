import { stdout } from "node:process";

import { EXIT } from "../docs/flags";
import { hasOption, type parseArgv } from "../lib/argv";
import { toFrontendBaseUrl } from "../lib/api-url";
import {
  emitError,
  emitProgress,
  type FailureEnvelope,
  type SuccessEnvelope,
} from "../lib/emit";
import { buildSummaryCard, formatSummaryCard } from "../lib/summary-card";
import { CliApiError, publishDraft } from "../lib/upload-client";
import type { ResolvedEnv } from "../lib/config";
import { publishHelp } from "../help";
import { runCreateAndUpload } from "./_shared";

// Per-command `NextAction` vocabulary. The shared layer only guarantees
// `{action: string}` exists on failure envelopes; each command declares
// its own tight union so adding a new variant is a local change.
export type PublishNextAction =
  | { action: "fix_poster"; reason: "too_small" | "placeholder_hash" | "low_entropy" }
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
 * Shape the `duplicate_already_published` envelope from the backend 409
 * body. Three redundant fields (`status`, `code`, `next_action.action`)
 * all say "not a publish" so agents branching on any one of them see the
 * failure. Only promotes known fields (`poster_id`, `event_url`) — any
 * other keys under `details` (e.g. `similarity`, future additions) stay
 * out so agents don't branch on shape they can't rely on.
 *
 * Exported for unit testing.
 */
export function buildDuplicateEnvelope(
  dup: Record<string, unknown>,
): FailureEnvelope {
  const posterId = typeof dup.poster_id === "string" ? dup.poster_id : "unknown";
  const eventUrl = typeof dup.event_url === "string" ? dup.event_url : null;
  const skip: PublishNextAction = {
    action: "skip",
    reason: "duplicate",
    existing_resource_id: posterId,
    existing_url: eventUrl,
  };
  return {
    status: "failure",
    code: "duplicate_already_published",
    message: `Event already published: poster_id=${posterId}`,
    next_action: skip,
    exit_code: EXIT.duplicate,
    published_new: false,
    existing_resource_id: posterId,
    existing_event_url: eventUrl,
  };
}

export async function runPublish(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(publishHelp());
    return;
  }

  const result = await runCreateAndUpload(parsed, env, {
    commandName: "publish",
    auditBlocks: true,
  });
  if (!result) return;

  const jsonOutput = hasOption(parsed, "json");

  emitProgress("publishing", { draft_id: result.draftId }, {
    jsonOutput,
    humanText: "Publishing...\n",
  });
  try {
    const publishResult = await publishDraft(result.apiUrl, result.token, result.draftId);
    const summary = buildSummaryCard(result.eventData, []);
    if (jsonOutput) {
      // The backend's `publishResult.status` collides with the
      // envelope-level `status` discriminant. Lift it into
      // `publish_status` so the discriminant stays unambiguous.
      const { status: publishStatus, ...publishRest } = publishResult;
      const envelope: SuccessEnvelope = {
        status: "success",
        code: "published",
        draft_id: result.draftId,
        publish_status: publishStatus,
        ...publishRest,
        published_new: !publishResult.is_duplicate,
        summary,
        check_warnings: result.checkWarnings,
      };
      stdout.write(`${JSON.stringify(envelope)}\n`);
    } else {
      stdout.write(`Published: ${publishResult.poster_id}\n`);
      const baseUrl = toFrontendBaseUrl(result.apiUrl);
      stdout.write(`Event: ${baseUrl}${publishResult.event_url}\n`);
      if (publishResult.is_duplicate) {
        stdout.write("(Duplicate of an existing event — server returned the canonical URL.)\n");
      }
      stdout.write(
        formatSummaryCard(summary, {
          closer: "Event is live. Refine in the web editor if anything looks off.",
        }),
      );
    }
  } catch (error) {
    if (error instanceof CliApiError) {
      const detail = error.body && typeof error.body === "object" ? (error.body as Record<string, unknown>).detail : undefined;
      const detailObj = detail && typeof detail === "object" ? (detail as Record<string, unknown>) : undefined;
      if (error.httpStatus === 409 && detailObj?.details && typeof detailObj.details === "object") {
        // Selective promotion of backend fields: the blind `...dup`
        // spread the old path used leaked arbitrary backend additions
        // (e.g. `similarity`) into the envelope and risked shadowing
        // canonical fields if the backend shipped matching keys.
        const envelope = buildDuplicateEnvelope(detailObj.details as Record<string, unknown>);
        emitError(envelope, { jsonOutput });
        return;
      }
    }
    throw error;
  }
}
