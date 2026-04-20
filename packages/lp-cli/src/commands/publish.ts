import { stdout } from "node:process";

import { EXIT } from "../docs/flags";
import { hasOption, type parseArgv } from "../lib/argv";
import { toFrontendBaseUrl } from "../lib/api-url";
import { emitError } from "../lib/emit";
import { buildSummaryCard, formatSummaryCard } from "../lib/summary-card";
import { CliApiError, publishDraft } from "../lib/upload-client";
import type { ResolvedEnv } from "../lib/config";
import { publishHelp } from "../help";
import { runCreateAndUpload } from "./_shared";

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

  process.stderr.write("Publishing...\n");
  try {
    const publishResult = await publishDraft(result.apiUrl, result.token, result.draftId);
    const summary = buildSummaryCard(result.eventData, []);
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify({ draft_id: result.draftId, ...publishResult, summary })}\n`,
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
        const dup = detailObj.details as Record<string, unknown>;
        const posterId = dup.poster_id ?? "unknown";
        const message = `Duplicate event detected: poster_id=${posterId}`;
        // `...dup` spread first so the canonical envelope fields below win if
        // the backend body accidentally ships a `kind`/`exit_code`/etc. key.
        emitError(
          {
            ...dup,
            ok: false,
            kind: "duplicate_event",
            message,
            remedy:
              "A matching event already exists. Do not retry — use the returned URL or edit the existing event.",
            exit_code: EXIT.duplicate,
            duplicate: true,
          },
          { jsonOutput, humanText: `${message}\n` },
        );
        return;
      }
    }
    throw error;
  }
}
