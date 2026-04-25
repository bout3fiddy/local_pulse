import { stdout } from "node:process";

import { hasOption, type parseArgv } from "../lib/argv";
import { toFrontendBaseUrl } from "../lib/api-url";
import { emitProgress, type SuccessEnvelope } from "../lib/emit";
import { buildSummaryCard, formatSummaryCard } from "../lib/summary-card";
import { publishDraft } from "../lib/upload-client";
import type { ResolvedEnv } from "../lib/config";
import { publishHelp } from "../help";
import { runCreateAndUpload } from "./_shared";

// Per-command `NextAction` vocabulary. The shared layer only guarantees
// `{action: string}` exists on failure envelopes; each command declares
// its own tight union so adding a new variant is a local change. The
// `duplicate_already_published` envelope is now produced by
// `lib/emit/remedies.ts#duplicate_event` (consumed via classifyError)
// rather than built inline here.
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
  // 409 duplicate, 5xx, auth, etc. all bubble up to the runner's
  // `classifyError` path — `lib/emit/remedies.ts` produces the canonical
  // failure envelope (including `duplicate_already_published` with the
  // `published_new: false` redundancy mirror).
  const publishResult = await publishDraft(
    result.apiUrl,
    result.token,
    result.draftId,
  );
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
}
