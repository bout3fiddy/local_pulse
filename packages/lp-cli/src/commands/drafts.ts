import { stdout } from "node:process";

import guideMarkdown from "../guides/draft-quality.md" with { type: "text" };

import { hasOption, readStringOption, type parseArgv } from "../lib/argv";
import { requireTokenForEnv } from "../lib/auth";
import { toFrontendBaseUrl } from "../lib/api-url";
import { fetchDrafts } from "../lib/cli-read-client";
import { DRAFT_STATUSES } from "../lib/cli-read-types";
import type { DraftListItem, DraftStatus } from "../lib/cli-read-types";
import type { ResolvedEnv } from "../lib/config";
import {
  draftsHelp,
  draftsListHelp,
  draftsCreateHelp,
  draftsGuideHelp,
  draftsLintHelp,
  draftsDeleteHelp,
} from "../help";
import { auditEventDraftData } from "../lib/event-draft-audit";
import type { AuditFinding } from "../lib/event-draft-audit";
import {
  readEventDraftDataFile,
  validateEventDraftData,
  type EventDraftData,
} from "../lib/event-draft-data";
import { deleteDraft } from "../lib/upload-client";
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
  } else if (subcommand === "guide") {
    parsed.positionals = parsed.positionals.slice(1);
    runDraftsGuide(parsed);
  } else if (subcommand === "lint") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsLint(parsed);
  } else if (subcommand === "delete") {
    parsed.positionals = parsed.positionals.slice(1);
    await runDraftsDelete(parsed, env);
  } else {
    throw new Error(
      "Usage: localpulse drafts <list|create|guide|lint|delete>. Run `localpulse drafts --help` for details.",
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
  const summary = buildSummaryCard(result.eventData);

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        draft_id: result.draftId,
        status: "ready",
        edit_url: `${baseUrl}/publish/edit/${result.draftId}`,
        summary,
      })}\n`,
    );
  } else {
    stdout.write(`Draft created: ${result.draftId}\n`);
    stdout.write(`Status: ready (not published)\n`);
    stdout.write(`Edit:   ${baseUrl}/publish/edit/${result.draftId}\n`);
    stdout.write(formatSummaryCard(summary));
  }
}

function runDraftsGuide(parsed: ReturnType<typeof parseArgv>): void {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsGuideHelp());
    return;
  }

  const section = readStringOption(parsed, "section");
  if (!section) {
    stdout.write(guideMarkdown);
    if (!guideMarkdown.endsWith("\n")) stdout.write("\n");
    return;
  }

  const extracted = extractGuideSection(guideMarkdown, section);
  if (!extracted) {
    const available = listGuideSections(guideMarkdown).join(", ");
    throw new Error(
      `Unknown guide section: \`${section}\`. Available: ${available}. Run \`localpulse drafts guide\` for the full charter.`,
    );
  }
  stdout.write(extracted);
  if (!extracted.endsWith("\n")) stdout.write("\n");
}

async function runDraftsLint(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsLintHelp());
    return;
  }

  const path = parsed.positionals[0];
  if (!path) {
    throw new Error(
      "Usage: localpulse drafts lint <event.json>. Reads the file (or `-` for stdin), validates the schema, and runs the quality audit offline (no network).",
    );
  }

  const jsonOutput = hasOption(parsed, "json");

  let rawPayload: unknown;
  try {
    rawPayload = await readEventDraftDataFile(path);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    if (jsonOutput) {
      stdout.write(`${JSON.stringify({ ok: false, stage: "read", file: path, error: message })}\n`);
    } else {
      process.stderr.write(`Failed to read ${path}: ${message}\n`);
    }
    process.exitCode = 1;
    return;
  }

  const validation = validateEventDraftData(rawPayload);
  if (!validation.ok) {
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify({ ok: false, stage: "schema", file: path, findings: validation.findings })}\n`,
      );
    } else {
      process.stderr.write(`Event JSON failed validation: ${path}\n`);
      for (const finding of validation.findings) {
        process.stderr.write(`  ${finding.field}: ${finding.message}\n`);
      }
    }
    process.exitCode = 1;
    return;
  }

  const eventData = validation.data!;
  const audit = auditEventDraftData(eventData);
  const card = buildSummaryCard(eventData);

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        ok: true,
        stage: "audit",
        file: path,
        audit_pass: audit.pass,
        findings: audit.findings,
        summary: card,
      })}\n`,
    );
    return;
  }

  stdout.write(`Lint: ${path}\n`);
  stdout.write(`Schema: valid\n`);
  stdout.write(formatSummaryCard(card));
  if (audit.findings.length === 0) {
    stdout.write(`Audit: clean\n`);
    return;
  }
  stdout.write(formatAllFindings(audit.findings));
}

async function runDraftsDelete(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsDeleteHelp());
    return;
  }

  const draftId = parsed.positionals[0];
  if (!draftId?.trim()) {
    throw new Error("Usage: localpulse drafts delete <draft_id>");
  }

  const jsonOutput = hasOption(parsed, "json");
  const apiUrl = env.api_url;
  const token = await requireTokenForEnv(env);

  await deleteDraft(apiUrl, token, draftId);

  if (jsonOutput) {
    stdout.write(`${JSON.stringify({ deleted: draftId, api_url: apiUrl })}\n`);
  } else {
    stdout.write(`Deleted draft ${draftId}.\n`);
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

// ---------------------------------------------------------------------------
// Guide section extraction
// ---------------------------------------------------------------------------

function extractGuideSection(markdown: string, name: string): string | null {
  const normalized = name.trim().toLowerCase();
  const lines = markdown.split("\n");
  let start = -1;
  let end = lines.length;
  for (let i = 0; i < lines.length; i += 1) {
    const match = /^##\s+(.+?)\s*$/.exec(lines[i] ?? "");
    if (!match) continue;
    const heading = match[1]!.trim().toLowerCase();
    if (start === -1) {
      if (heading === normalized) start = i;
    } else {
      end = i;
      break;
    }
  }
  if (start === -1) return null;
  return lines.slice(start, end).join("\n").trimEnd() + "\n";
}

function listGuideSections(markdown: string): string[] {
  const sections: string[] = [];
  for (const line of markdown.split("\n")) {
    const match = /^##\s+(.+?)\s*$/.exec(line);
    if (match) sections.push(match[1]!.trim().toLowerCase());
  }
  return sections;
}

// ---------------------------------------------------------------------------
// Summary card
// ---------------------------------------------------------------------------

export type DraftSummaryCard = {
  paragraphs: {
    count: number;
    max_sentences: number;
    max_words: number;
  };
  entities: {
    count: number;
    with_links: number;
  };
  embeds: number;
  top_suggestions: AuditFinding[];
};

function buildSummaryCard(data: EventDraftData): DraftSummaryCard {
  const paragraphs = data.description_paragraphs ?? [];
  const entities = data.entities ?? [];
  const embeds = data.embed_urls ?? [];

  const sentences = paragraphs.map(countSentences);
  const words = paragraphs.map(countWords);
  const withLinks = entities.filter((e) => (e.links?.length ?? 0) > 0).length;
  const audit = auditEventDraftData(data);

  return {
    paragraphs: {
      count: paragraphs.length,
      max_sentences: sentences.length ? Math.max(...sentences) : 0,
      max_words: words.length ? Math.max(...words) : 0,
    },
    entities: {
      count: entities.length,
      with_links: withLinks,
    },
    embeds: embeds.length,
    top_suggestions: audit.findings.slice(0, 3),
  };
}

function formatSummaryCard(card: DraftSummaryCard): string {
  const lines: string[] = ["", "Summary:"];
  lines.push(
    `  Paragraphs: ${card.paragraphs.count}` +
      (card.paragraphs.count > 0
        ? ` (max ${card.paragraphs.max_sentences} sentences / ${card.paragraphs.max_words} words)`
        : ""),
  );
  lines.push(`  Entities:   ${card.entities.count} (${card.entities.with_links}/${card.entities.count} have links)`);
  lines.push(`  Embeds:     ${card.embeds}`);
  if (card.top_suggestions.length > 0) {
    lines.push("Top suggestions:");
    for (const f of card.top_suggestions) {
      lines.push(`  • ${f.field}: ${f.action}`);
    }
    lines.push("Run `localpulse drafts guide` for the full charter.");
  }
  lines.push("");
  return lines.join("\n");
}

function formatAllFindings(findings: AuditFinding[]): string {
  const count = findings.length;
  const lines: string[] = [`Audit: ${count} issue${count === 1 ? "" : "s"} found:`];
  for (const f of findings) {
    lines.push(`  ${f.field}`);
    lines.push(`    ${f.message}`);
    lines.push(`    -> ${f.action}`);
  }
  lines.push("");
  return lines.join("\n");
}

function countSentences(paragraph: string): number {
  const matches = paragraph.match(/[.!?]+/g);
  return matches ? matches.length : 0;
}

function countWords(paragraph: string): number {
  const tokens = paragraph.trim().split(/\s+/).filter(Boolean);
  return tokens.length;
}
