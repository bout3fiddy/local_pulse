import { stdout } from "node:process";

import { EXIT } from "../docs/flags";
import { hasOption, type parseArgv } from "../lib/argv";
import { toFrontendBaseUrl } from "../lib/api-url";
import { emitError, emitProgress, type ErrorEnvelope } from "../lib/emit";
import { buildSummaryCard, formatSummaryCard } from "../lib/summary-card";
import { CliApiError, publishDraft } from "../lib/upload-client";
import type { ResolvedEnv } from "../lib/config";
import { publishHelp } from "../help";
import { runCreateAndUpload } from "./_shared";

/**
 * Shape the `duplicate_event` envelope from the backend 409 body. Only
 * promotes known fields (`poster_id`, `event_url`) — any other keys
 * under `details` (e.g. `similarity`, future additions) stay out of the
 * envelope so agents don't branch on shape they can't rely on.
 *
 * Exported for unit testing.
 */
export function buildDuplicateEnvelope(
  dup: Record<string, unknown>,
): ErrorEnvelope {
  const posterId = typeof dup.poster_id === "string" ? dup.poster_id : "unknown";
  const eventUrl = typeof dup.event_url === "string" ? dup.event_url : undefined;
  return {
    ok: false,
    kind: "duplicate_event",
    message: `Duplicate event detected: poster_id=${posterId}`,
    remedy: eventUrl
      ? "A matching event already exists. Do not retry — use `event_url` or edit the existing event."
      : "A matching event already exists. Do not retry — look the event up via `localpulse search` and use it, or edit the existing event.",
    exit_code: EXIT.duplicate,
    duplicate: true,
    poster_id: posterId,
    ...(eventUrl ? { event_url: eventUrl } : {}),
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
      stdout.write(
        `${JSON.stringify({
          ok: true,
          draft_id: result.draftId,
          ...publishResult,
          summary,
          check_warnings: result.checkWarnings,
        })}\n`,
      );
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
        emitError(envelope, { jsonOutput, humanText: `${envelope.message}\n` });
        return;
      }
    }
    throw error;
  }
}
