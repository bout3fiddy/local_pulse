import { stdout } from "node:process";

import { hasOption, readStringOption, validateFlags, type ResolvedEnv, type parseArgv } from "../../lib/runtime";
import { ensureAuthenticatedToken } from "../../lib/auth";
import {
  DRAFT_STATUSES,
  fetchDrafts,
  toFrontendBaseUrl,
  type DraftListItem,
  type DraftStatus,
} from "../../lib/wire";
import { draftsListHelp } from "../../help";
import { VALID_DRAFT_STATUSES } from "./_shared";

function countByStatus(drafts: DraftListItem[]): Record<DraftStatus, number> {
  const counts: Record<DraftStatus, number> = { uploading: 0, processing: 0, ready: 0, failed: 0 };
  for (const d of drafts) counts[d.status]++;
  return counts;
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

export async function runDraftsList(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsListHelp());
    return;
  }
  validateFlags(parsed, "drafts/list", "drafts list");

  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = !jsonOutput && hasOption(parsed, "quiet");
  const statusFilter = readStringOption(parsed, "status");

  if (statusFilter && !VALID_DRAFT_STATUSES.has(statusFilter)) {
    const allowed = DRAFT_STATUSES.map((s) => `\`${s}\``).join(", ");
    throw new Error(
      `\`--status\` must be one of: ${allowed}.\n  localpulse drafts list --status failed`,
    );
  }

  const apiUrl = env.api_url;
  const token = await ensureAuthenticatedToken(env, parsed);
  const drafts = await fetchDrafts(apiUrl, token, statusFilter as DraftStatus | undefined);
  const counts = countByStatus(drafts);

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({ status: "success", code: "drafts_listed", total: drafts.length, counts, drafts }, null, 2)}\n`,
    );
    return;
  }

  if (quietOutput) {
    for (const draft of drafts) {
      stdout.write(`${draft.id}\n`);
    }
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
