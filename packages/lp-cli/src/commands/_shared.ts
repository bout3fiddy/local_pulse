import { stdout } from "node:process";

import { EXIT } from "../docs/flags";
import { hasOption, type parseArgv } from "../lib/argv";
import { emitError, emitSchemaInvalid } from "../lib/emit";
import { ensureAuthenticatedToken } from "../lib/ensure-auth";
import { auditEventDraftData, formatAuditFindings, type AuditFinding } from "../lib/event-draft-audit";
import { readEventDraftDataFile, validateEventDraftData, type EventDraftData } from "@localpulse/api-contracts";
import {
  createEventDraft,
  deleteDraft,
  detectMediaType,
  patchDraftEventData,
  uploadDraftMedia,
} from "../lib/upload-client";
import { checkVenueWithPlaces } from "../lib/venue-check";
import type { ResolvedEnv } from "../lib/config";

export type CreateAndUploadResult = {
  draftId: string;
  eventData: EventDraftData;
  apiUrl: string;
  token: string;
  /** Pre-upload audit findings (schema audit + venue check). Empty when
   * `--force` bypasses the audit, or when every check passed. Plumbed
   * through so `buildSummaryCard(eventData, findings)` surfaces venue
   * issues that the internal `auditEventDraftData` call cannot see. */
  findings: AuditFinding[];
  /** True when `--force` bypassed the audit — findings is `[]` but that
   * means "we didn't look", not "it passed". Callers that emit JSON must
   * branch on this (via `buildAuditSummary`) so automation keyed off
   * `audit.pass` cannot mistake a bypass for a clean draft. */
  auditSkipped: boolean;
};

/** Discriminated-union shape for the `audit` block in `--json` output.
 * When `skipped` is true, `pass`/`findings` are intentionally omitted so
 * automation must check `skipped` first; otherwise both are present. */
export type AuditSummary =
  | { skipped: true }
  | { skipped: false; pass: boolean; findings: AuditFinding[] };

export function buildAuditSummary(args: {
  skipped: boolean;
  findings: AuditFinding[];
}): AuditSummary {
  if (args.skipped) return { skipped: true };
  return { skipped: false, pass: args.findings.length === 0, findings: args.findings };
}

const MIN_MEDIA_FILE_SIZE = 100;

function reportFindings(
  findings: AuditFinding[],
  opts: { jsonOutput: boolean; blocks: boolean },
): "continue" | "block" {
  if (findings.length === 0) return "continue";
  if (opts.blocks) {
    // Blocking audit (publish without --force): emit the canonical error
    // envelope so agents branch on kind === "audit_blocking". Exit 1 signals
    // the block; `findings` and `audit_pass:false` are preserved for
    // callers that previously keyed off those fields.
    const count = findings.length;
    emitError(
      {
        ok: false,
        kind: "audit_blocking",
        message: `Audit blocked publish: ${count} finding${count === 1 ? "" : "s"}. Fix or rerun with --force.`,
        remedy: "Resolve findings or rerun with --force.",
        exit_code: EXIT.general,
        audit_pass: false,
        findings,
      },
      {
        jsonOutput: opts.jsonOutput,
        humanText: `${formatAuditFindings(findings)}Use --force to bypass the audit.\n`,
      },
    );
    return "block";
  }
  // Non-blocking warn (drafts create, publish --force): warnings go to
  // stderr only. Callers fold findings into their final stdout JSON so
  // `--json | jq` stays a single valid document.
  process.stderr.write(formatAuditFindings(findings));
  return "continue";
}

export async function validateMediaFilePaths(primary: string, extras: string[]): Promise<void> {
  const { stat } = await import("node:fs/promises");
  if (extras.length > 2) {
    throw new Error("At most 2 extra media files allowed.");
  }
  const check = async (path: string, label: string) => {
    if (!path?.trim()) {
      throw new Error(`${label} path is empty`);
    }
    let info;
    try {
      info = await stat(path);
    } catch {
      throw new Error(`File not found: ${path} (${label})`);
    }
    if (info.size < MIN_MEDIA_FILE_SIZE) {
      throw new Error(`${label} file is too small (${info.size} bytes, minimum ${MIN_MEDIA_FILE_SIZE}): ${path}`);
    }
  };
  await check(primary, "poster");
  for (const [i, p] of extras.entries()) {
    await check(p, `extra-media[${i}]`);
  }
}

export async function runCreateAndUpload(
  parsed: ReturnType<typeof parseArgv>,
  env: ResolvedEnv,
  opts: { commandName: "publish" | "drafts create"; auditBlocks: boolean; draftStatus?: string },
): Promise<CreateAndUploadResult | null> {
  if (parsed.positionals.length < 2) {
    throw new Error(
      `Usage: localpulse ${opts.commandName} <event.json> <poster.jpg> [extra1] [extra2]. Run \`localpulse ${opts.commandName} --help\` for details.`,
    );
  }
  if (parsed.positionals.length > 4) {
    throw new Error(`${opts.commandName} accepts at most one event JSON + 3 media files (1 primary + 2 extras).`);
  }

  const eventJsonPath = parsed.positionals[0];
  const primaryMedia = parsed.positionals[1];
  const extraMedia = parsed.positionals.slice(2);

  const jsonOutput = hasOption(parsed, "json");
  const dryRun = hasOption(parsed, "dry-run");
  const force = hasOption(parsed, "force");

  // Schema validation
  const rawPayload = await readEventDraftDataFile(eventJsonPath);
  const validation = validateEventDraftData(rawPayload);

  if (!validation.ok) {
    emitSchemaInvalid({
      file: eventJsonPath,
      findings: validation.findings,
      jsonOutput,
      remedy: "Fix the reported fields and rerun `localpulse drafts lint` until clean.",
      extra: { valid: false },
    });
    return null;
  }

  const eventData = validation.data!;
  const apiUrl = env.api_url;

  await validateMediaFilePaths(primaryMedia, extraMedia);

  if (dryRun) {
    let dryRunFindings: AuditFinding[] = [];
    if (!force) {
      dryRunFindings = auditEventDraftData(eventData).findings;
      if (reportFindings(dryRunFindings, { jsonOutput, blocks: opts.auditBlocks }) === "block") {
        return null;
      }
    }
    const summary = {
      dry_run: true as const,
      valid: true,
      event_json: eventJsonPath,
      primary_media: primaryMedia,
      extra_media_count: extraMedia.length,
      title: eventData.title,
      venue: eventData.venue_name,
      api_url: env.api_url,
      audit: buildAuditSummary({ skipped: force, findings: dryRunFindings }),
    };
    if (jsonOutput) {
      stdout.write(`${JSON.stringify(summary)}\n`);
    } else {
      stdout.write(`Dry run passed: ${eventJsonPath}\n`);
      stdout.write(`  Title:  ${summary.title}\n`);
      stdout.write(`  Venue:  ${summary.venue}\n`);
      stdout.write(`  Media:  ${primaryMedia}${extraMedia.length ? ` (+${extraMedia.length} extra)` : ""}\n`);
      stdout.write(`  API:    ${summary.api_url}\n`);
    }
    return null;
  }

  const token = await ensureAuthenticatedToken(env, parsed);

  let findings: AuditFinding[] = [];
  if (!force) {
    const audit = auditEventDraftData(eventData);
    const venueFindings = await checkVenueWithPlaces(
      eventData.venue_name,
      eventData.venue_city,
      apiUrl,
      token,
    );
    findings = [...audit.findings, ...venueFindings];
    if (reportFindings(findings, { jsonOutput, blocks: opts.auditBlocks }) === "block") {
      return null;
    }
  }

  process.stderr.write("Creating draft...\n");
  const draft = await createEventDraft(apiUrl, token);
  process.stderr.write(`Draft created: ${draft.id}\n`);

  try {
    const allMedia = [primaryMedia, ...extraMedia];
    for (const [index, mediaPath] of allMedia.entries()) {
      process.stderr.write(`Uploading media ${index + 1}/${allMedia.length}: ${mediaPath}\n`);
      await uploadDraftMedia(apiUrl, token, draft.id, mediaPath, {
        mediaType: detectMediaType(mediaPath),
        sortOrder: index,
        isPrimary: index === 0,
      });
    }

    process.stderr.write("Saving event data...\n");
    await patchDraftEventData(apiUrl, token, draft.id, eventData,
      opts.draftStatus ? { status: opts.draftStatus } : undefined);
  } catch (err) {
    process.stderr.write(`Upload failed, cleaning up draft ${draft.id}...\n`);
    try {
      await deleteDraft(apiUrl, token, draft.id);
      process.stderr.write("Draft cleaned up.\n");
    } catch {
      process.stderr.write("Warning: failed to clean up draft. It may remain in 'uploading' state.\n");
    }
    throw err;
  }

  return { draftId: draft.id, eventData, apiUrl, token, findings, auditSkipped: force };
}
