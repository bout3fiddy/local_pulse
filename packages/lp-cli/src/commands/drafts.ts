import { stdout } from "node:process";

import { hasOption, readStringOption, type parseArgv } from "../lib/argv";
import { requireTokenForEnv } from "../lib/auth";
import { toFrontendBaseUrl } from "../lib/api-url";
import { fetchDrafts } from "../lib/cli-read-client";
import { DRAFT_STATUSES } from "../lib/cli-read-types";
import type { DraftListItem, DraftStatus } from "../lib/cli-read-types";
import type { ResolvedEnv } from "../lib/config";
import { draftsHelp, draftsListHelp, draftsCreateHelp } from "../help";
import { runCreateAndUpload } from "./_shared";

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
  } else {
    throw new Error(
      "Usage: localpulse drafts <list|create>. Run `localpulse drafts --help` for details.",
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

  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ draft_id: result.draftId, status: "ready", edit_url: `${baseUrl}/publish/edit/${result.draftId}` })}\n`);
  } else {
    stdout.write(`Draft created: ${result.draftId}\n`);
    stdout.write(`Status: ready (not published)\n`);
    stdout.write(`Edit:   ${baseUrl}/publish/edit/${result.draftId}\n`);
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
