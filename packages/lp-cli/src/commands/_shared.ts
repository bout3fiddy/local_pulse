import { createHash } from "node:crypto";
import { stdout } from "node:process";

import { EXIT } from "../docs/flags";
import { hasOption, readStringOption, type parseArgv } from "../lib/argv";
import { emitError, emitProgress, emitSchemaInvalid } from "../lib/emit";
import { ensureAuthenticatedToken } from "../lib/ensure-auth";
import {
  auditEmbedUrlLiveness,
  auditEventDraftData,
  formatAuditFindings,
  type AuditFinding,
} from "../lib/event-draft-audit";
import { readEventDraftDataFile, validateEventDraftData, type EventDraftData } from "@localpulse/api-contracts";
import {
  createEventDraft,
  deleteDraft,
  detectMediaType,
  patchDraftEventData,
  uploadDraftMedia,
} from "../lib/upload-client";
import { fetchDraft } from "../lib/cli-read-client";
import { checkVenueWithPlaces } from "../lib/venue-check";
import type { ResolvedEnv } from "../lib/config";

export type CreateAndUploadResult = {
  draftId: string;
  eventData: EventDraftData;
  apiUrl: string;
  token: string;
  /** Pre-upload audit findings (schema audit + venue check + URL liveness).
   * Non-dismissible findings block publish; dismissible ones (`embed_urls`
   * missing, `performers` missing on music events) can be waived via
   * `--dismiss-embeds-warning` / `--dismiss-entities-warning` and are
   * recorded separately on `dismissedFindings` with the reason text. */
  findings: AuditFinding[];
  /** Findings the caller explicitly dismissed with a scoped flag. Never
   * "skipped" (we always ran the audit); just "reviewed and overridden
   * by the caller with a reason". The reason is surfaced on stderr so
   * a human operator can see what was waived — there is no backend
   * audit-log write. */
  dismissedFindings: DismissedFinding[];
  /** Non-blocking network-probe warnings (embed liveness couldn't
   * complete, venue-check unreachable). Threaded out so `publish --json`
   * can surface them as `check_warnings[]` instead of silently dropping
   * them when stderr isn't being read. */
  checkWarnings: AuditFinding[];
};

export interface DismissedFinding {
  readonly rule: "embeds" | "entities";
  readonly reason: string;
  readonly finding: AuditFinding;
}

/** Discriminated-union shape for the `audit` block in `--json` output.
 * `dismissals` lists the scoped waivers the caller applied. Automation
 * keyed off `pass` must branch on `dismissals.length > 0` to distinguish
 * "clean" from "overridden with a reason". */
export type AuditSummary = {
  pass: boolean;
  findings: AuditFinding[];
  dismissals: DismissedFinding[];
};

export function buildAuditSummary(args: {
  findings: AuditFinding[];
  dismissals: DismissedFinding[];
}): AuditSummary {
  return {
    pass: args.findings.length === 0 && args.dismissals.length === 0,
    findings: args.findings,
    dismissals: args.dismissals,
  };
}

const DISMISSAL_REASON_MIN_LENGTH = 20;

interface Dismissals {
  readonly embeds?: string;
  readonly entities?: string;
}

function readDismissals(parsed: ReturnType<typeof parseArgv>): Dismissals {
  const embedsReason = readStringOption(parsed, "dismiss-embeds-warning");
  const entitiesReason = readStringOption(parsed, "dismiss-entities-warning");
  for (const [flag, reason] of [
    ["--dismiss-embeds-warning", embedsReason],
    ["--dismiss-entities-warning", entitiesReason],
  ] as const) {
    if (reason !== undefined && reason.trim().length < DISMISSAL_REASON_MIN_LENGTH) {
      throw new Error(
        `${flag} requires a reason of at least ${DISMISSAL_REASON_MIN_LENGTH} characters. Got: "${reason}".`,
      );
    }
  }
  return {
    embeds: embedsReason?.trim(),
    entities: entitiesReason?.trim(),
  };
}

/** Route a finding to its dismissal bucket, if any. Mapping matches the
 * field names emitted by `auditEmbedPresence` (embed_urls) and
 * `auditLineup`/`auditPerformersWithoutEntities` (performers/entities). */
function dismissalRuleFor(finding: AuditFinding): "embeds" | "entities" | null {
  if (finding.field === "embed_urls") return "embeds";
  if (finding.field === "performers" || finding.field === "entities") return "entities";
  return null;
}

function partitionDismissible(
  findings: AuditFinding[],
  dismissals: Dismissals,
): { blocking: AuditFinding[]; dismissed: DismissedFinding[] } {
  const blocking: AuditFinding[] = [];
  const dismissed: DismissedFinding[] = [];
  for (const finding of findings) {
    const rule = dismissalRuleFor(finding);
    if (rule === "embeds" && dismissals.embeds) {
      dismissed.push({ rule, reason: dismissals.embeds, finding });
      continue;
    }
    if (rule === "entities" && dismissals.entities) {
      dismissed.push({ rule, reason: dismissals.entities, finding });
      continue;
    }
    blocking.push(finding);
  }
  return { blocking, dismissed };
}

const MIN_MEDIA_FILE_SIZE = 100;

function reportFindings(
  findings: AuditFinding[],
  dismissed: DismissedFinding[],
  opts: { jsonOutput: boolean; blocks: boolean },
): "continue" | "block" {
  // Surface the dismissals on stderr for humans — in `--json` mode the
  // receipts already ride on `audit.dismissals[]` in stdout JSON, so
  // duplicating them to stderr is noise for agent orchestrators.
  if (dismissed.length > 0 && !opts.jsonOutput) {
    const lines = dismissed
      .map((d) => `  [dismissed:${d.rule}] ${d.finding.field}: ${d.finding.message} — reason: ${d.reason}`)
      .join("\n");
    process.stderr.write(`Audit findings dismissed:\n${lines}\n`);
  }

  if (findings.length === 0) return "continue";
  if (opts.blocks) {
    // Blocking audit (publish): emit the canonical error envelope so
    // agents branch on kind === "audit_blocking". Exit 1 signals the
    // block. Dismissible findings (embed_urls / performers / entities)
    // can be waived with `--dismiss-embeds-warning="<reason>"` or
    // `--dismiss-entities-warning="<reason>"` (minimum 20-char reason).
    // Non-dismissible findings (past datetime, trivial title/venue, URL
    // shape, URL liveness, description, pricing, etc.) never waive —
    // fix them in the draft.
    const count = findings.length;
    emitError(
      {
        ok: false,
        kind: "audit_blocking",
        message: `Audit blocked publish: ${count} finding${count === 1 ? "" : "s"}.`,
        remedy:
          "Fix the findings. Embed-missing and lineup-missing findings may be waived with `--dismiss-embeds-warning=\"<reason>\"` / `--dismiss-entities-warning=\"<reason>\"` (reason ≥20 chars).",
        exit_code: EXIT.general,
        audit_pass: false,
        findings,
      },
      {
        jsonOutput: opts.jsonOutput,
        humanText: `${formatAuditFindings(findings)}Dismissible findings accept a scoped --dismiss-*-warning="<reason>" flag; non-dismissible ones must be fixed in the draft.\n`,
      },
    );
    return "block";
  }
  // Non-blocking warn (drafts create): warnings go to stderr only.
  // Callers fold findings into their final stdout JSON so `--json | jq`
  // stays a single valid document.
  process.stderr.write(formatAuditFindings(findings));
  return "continue";
}

async function readFileAndHash(path: string): Promise<{ bytes: Buffer; sha256Hex: string }> {
  const { readFile } = await import("node:fs/promises");
  const bytes = await readFile(path);
  const sha256Hex = createHash("sha256").update(bytes).digest("hex");
  return { bytes, sha256Hex };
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

  if (hasOption(parsed, "force")) {
    throw new Error(
      "`--force` has been removed. Use `--dismiss-embeds-warning=\"<reason>\"` or `--dismiss-entities-warning=\"<reason>\"` for dismissible findings (reason ≥20 chars). Non-dismissible findings (past datetime, URL shape, URL liveness, etc.) must be fixed in the draft.",
    );
  }
  const dismissals = readDismissals(parsed);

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
    const dryRunAudit = auditEventDraftData(eventData);
    const { blocking, dismissed } = partitionDismissible(dryRunAudit.findings, dismissals);
    if (reportFindings(blocking, dismissed, { jsonOutput, blocks: opts.auditBlocks }) === "block") {
      return null;
    }
    const summary = {
      ok: true as const,
      dry_run: true as const,
      valid: true,
      event_json: eventJsonPath,
      primary_media: primaryMedia,
      extra_media_count: extraMedia.length,
      title: eventData.title,
      venue: eventData.venue_name,
      api_url: env.api_url,
      audit: buildAuditSummary({ findings: blocking, dismissals: dismissed }),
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

  const audit = auditEventDraftData(eventData);
  // Venue check (Places API) and embed URL liveness (oEmbed probes)
  // are independent network-bound checks; run them concurrently so the
  // publish hot path pays the slower of the two, not their sum.
  // Liveness check is only meaningful before a commit, so we skip it
  // for `drafts create` where the user is iterating. `findings` = real
  // not_found results (should block); `warnings` = transient network
  // failures (DNS/timeout) that we surface but never block on.
  const [venueCheck, liveness] = await Promise.all([
    checkVenueWithPlaces(
      eventData.venue_name,
      eventData.venue_city,
      apiUrl,
      token,
    ),
    opts.auditBlocks
      ? auditEmbedUrlLiveness(eventData)
      : Promise.resolve({
          findings: [] as AuditFinding[],
          warnings: [] as AuditFinding[],
        }),
  ]);
  const allFindings = [
    ...audit.findings,
    ...venueCheck.findings,
    ...liveness.findings,
  ];
  const checkWarnings: AuditFinding[] = [
    ...venueCheck.warnings,
    ...liveness.warnings,
  ];
  if (checkWarnings.length > 0 && !jsonOutput) {
    process.stderr.write("Check warnings (non-blocking):\n");
    process.stderr.write(formatAuditFindings(checkWarnings));
  }
  const { blocking, dismissed } = partitionDismissible(allFindings, dismissals);
  if (reportFindings(blocking, dismissed, { jsonOutput, blocks: opts.auditBlocks }) === "block") {
    return null;
  }
  // `findings` on the return value is the post-dismissal remainder —
  // callers format it into the summary card + JSON output.
  const findings: AuditFinding[] = blocking;

  // Read + hash the primary poster once. Hash enables the backend's
  // `(user, poster_sha256)` active-draft dedupe; bytes are reused for
  // the media upload so we don't re-read a multi-MB video off disk.
  const primary = await readFileAndHash(primaryMedia);

  const progress = (
    event: string,
    data: Record<string, unknown>,
    humanText: string,
  ): void => emitProgress(event, data, { jsonOutput, humanText });

  progress("draft_creating", {}, "Creating draft...\n");
  const draft = await createEventDraft(apiUrl, token, { primaryPosterSha256: primary.sha256Hex });
  if (draft.collision === "existing") {
    progress("draft_reused", { draft_id: draft.id }, `Continuing existing draft: ${draft.id}\n`);
  } else {
    progress("draft_created", { draft_id: draft.id }, `Draft created: ${draft.id}\n`);
  }

  // On collision the existing draft *usually* already has its primary
  // attached — but an interrupted previous run can leave the draft in
  // `uploading` with no `primary_media_url`. Skipping the primary for
  // those would publish with missing media. Probe the draft and decide
  // per-slot: upload the primary only if it's missing upstream, and
  // always attempt the extras (postgres-side dedupe is none for them,
  // and skipping extras silently loses gallery updates when the user
  // re-publishes the same poster with changed extras).
  const collided = draft.collision === "existing";
  let primaryAlreadyUploaded = false;
  if (collided) {
    try {
      const existing = await fetchDraft(apiUrl, token, draft.id);
      if (existing.primary_media_url) {
        primaryAlreadyUploaded = true;
      } else {
        progress(
          "draft_primary_missing",
          { draft_id: draft.id },
          "Existing draft has no primary media; re-uploading.\n",
        );
      }
    } catch (err) {
      // Couldn't read back the draft — err on the side of re-uploading
      // the primary rather than publishing into a missing-media failure.
      const detail = err instanceof Error ? err.message : String(err);
      progress(
        "draft_verify_failed",
        { draft_id: draft.id, error: detail },
        `Could not verify existing draft media (${detail}); re-uploading.\n`,
      );
    }
  }

  try {
    // Build the upload list: skip the primary only when collision showed
    // it's already upstream. Extras are always re-sent so a follow-up
    // run with updated gallery files takes effect.
    const uploads: Array<{ path: string; isPrimary: boolean }> = [];
    if (!primaryAlreadyUploaded) {
      uploads.push({ path: primaryMedia, isPrimary: true });
    }
    for (const extra of extraMedia) {
      uploads.push({ path: extra, isPrimary: false });
    }
    for (const [index, upload] of uploads.entries()) {
      progress(
        "media_uploading",
        { index: index + 1, total: uploads.length, path: upload.path },
        `Uploading media ${index + 1}/${uploads.length}: ${upload.path}\n`,
      );
      await uploadDraftMedia(apiUrl, token, draft.id, upload.path, {
        mediaType: detectMediaType(upload.path),
        sortOrder: index,
        isPrimary: upload.isPrimary,
        prefetchedBytes: upload.isPrimary ? primary.bytes : undefined,
      });
    }

    progress("event_data_saving", { draft_id: draft.id }, "Saving event data...\n");
    await patchDraftEventData(apiUrl, token, draft.id, eventData,
      opts.draftStatus ? { status: opts.draftStatus } : undefined);
  } catch (err) {
    // Only delete drafts WE created in this run. A collision reused an
    // existing draft the user already owned — deleting it on a
    // transient patch/upload failure would destroy in-progress work.
    if (!collided) {
      progress(
        "draft_cleanup_starting",
        { draft_id: draft.id },
        `Upload failed, cleaning up draft ${draft.id}...\n`,
      );
      try {
        await deleteDraft(apiUrl, token, draft.id);
        progress("draft_cleanup_done", { draft_id: draft.id }, "Draft cleaned up.\n");
      } catch {
        progress(
          "draft_cleanup_failed",
          { draft_id: draft.id },
          "Warning: failed to clean up draft. It may remain in 'uploading' state.\n",
        );
      }
    } else {
      progress(
        "collision_upload_failed",
        { draft_id: draft.id },
        `Upload failed on existing draft ${draft.id}; leaving it in place (collision-reuse path). Retry to continue.\n`,
      );
    }
    throw err;
  }

  return {
    draftId: draft.id,
    eventData,
    apiUrl,
    token,
    findings,
    dismissedFindings: dismissed,
    checkWarnings,
  };
}
