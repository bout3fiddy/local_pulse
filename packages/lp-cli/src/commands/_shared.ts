import { stdout } from "node:process";

import { EXIT } from "../docs/flags";
import {
  hasOption,
  readStringOption,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import { emitError, emitProgress, emitSchemaInvalid, type FailureEnvelope } from "../lib/emit";
import { ensureAuthenticatedToken } from "../lib/auth";
import {
  auditEmbedUrlLiveness,
  auditEventDraftData,
  auditPosterContent,
  checkVenueWithPlaces,
  formatAuditFindings,
  readRecentPosterHashes,
  recordPostAuditSession,
  resolvePosterFile,
  type AuditFinding,
  type PosterAuditFinding,
  type PosterAuditResult,
  type ResolvedPosterFile,
} from "../lib/audit";
import { readEventDraftDataFile, validateEventDraftData, type EventDraftData } from "@localpulse/api-contracts";
import {
  createEventDraft,
  deleteDraft,
  detectMediaType,
  fetchDraft,
  patchDraftEventData,
  uploadDraftMedia,
} from "../lib/wire";

export type CreateAndUploadResult = {
  draftId: string;
  eventData: EventDraftData;
  apiUrl: string;
  token: string;
  /** Pre-upload audit findings (schema audit + venue check + URL liveness).
   * On `publish` any finding blocks; on `drafts create` they warn only. */
  findings: AuditFinding[];
  /** Non-blocking network-probe warnings (embed liveness couldn't
   * complete, venue-check unreachable). Threaded out so `publish --json`
   * can surface them as `check_warnings[]` instead of silently dropping
   * them when stderr isn't being read. */
  checkWarnings: AuditFinding[];
};

export type AuditSummary = {
  pass: boolean;
  findings: AuditFinding[];
};

export function buildAuditSummary(args: {
  findings: AuditFinding[];
}): AuditSummary {
  return {
    pass: args.findings.length === 0,
    findings: args.findings,
  };
}

const REUSE_POSTER_REASON_MIN_LENGTH = 20;

function readReusePosterReason(
  parsed: ReturnType<typeof parseArgv>,
): string | undefined {
  const reason = readStringOption(parsed, "reuse-poster");
  if (reason === undefined) return undefined;
  const trimmed = reason.trim();
  if (trimmed.length < REUSE_POSTER_REASON_MIN_LENGTH) {
    throw new Error(
      `--reuse-poster requires a reason of at least ${REUSE_POSTER_REASON_MIN_LENGTH} characters. Got: "${reason}".`,
    );
  }
  return trimmed;
}

/** Reject flags that were removed in past releases with a message that
 * names the replacement. Without these, an agent on stale help text
 * silently falls through to a working invocation. */
const REMOVED_FLAGS: ReadonlyArray<{ name: string; message: string }> = [
  {
    name: "force",
    message:
      "`--force` has been removed. There is no audit bypass: fix the finding in the event JSON, or for music-specific gates on non-music events declare `is_music_event: false`.",
  },
  {
    name: "dismiss-embeds-warning",
    message:
      "--dismiss-embeds-warning has been removed. There is no per-invocation override for music-specific audits. For non-music events, declare `is_music_event: false` in the event JSON; for music events, fix the finding (add a canonical embed or a performer/entity).",
  },
  {
    name: "dismiss-entities-warning",
    message:
      "--dismiss-entities-warning has been removed. There is no per-invocation override for music-specific audits. For non-music events, declare `is_music_event: false` in the event JSON; for music events, fix the finding (add a canonical embed or a performer/entity).",
  },
];

function rejectRemovedFlags(parsed: ReturnType<typeof parseArgv>): void {
  for (const { name, message } of REMOVED_FLAGS) {
    if (hasOption(parsed, name)) {
      throw new Error(message);
    }
  }
}

function reportFindings(
  findings: AuditFinding[],
  opts: { jsonOutput: boolean; blocks: boolean },
): "continue" | "block" {
  if (findings.length === 0) return "continue";
  if (opts.blocks) {
    const count = findings.length;
    const envelope: FailureEnvelope = {
      status: "failure",
      code: "audit_blocking",
      message: `Audit blocked publish: ${count} finding${count === 1 ? "" : "s"}.`,
      next_action: { action: "fix_audit" },
      exit_code: EXIT.general,
      audit_pass: false,
      findings,
    };
    emitError(envelope, {
      jsonOutput: opts.jsonOutput,
      humanText: `${formatAuditFindings(findings)}Fix the finding(s) above. For music-specific gates (embeds, performers, entities) on non-music events, declare \`is_music_event: false\` in the event JSON instead.\n`,
    });
    return "block";
  }
  // Non-blocking warn (drafts create): warnings go to stderr only.
  // Callers fold findings into their final stdout JSON so `--json | jq`
  // stays a single valid document.
  process.stderr.write(formatAuditFindings(findings));
  return "continue";
}

export async function resolveMediaFiles(
  primary: string,
  extras: string[],
): Promise<ResolvedPosterFile[]> {
  if (extras.length > 2) {
    throw new Error("At most 2 extra media files allowed.");
  }
  const out: ResolvedPosterFile[] = [];
  out.push(await resolvePosterFile(primary, true));
  for (const path of extras) {
    out.push(await resolvePosterFile(path, false));
  }
  return out;
}

/** Format a poster-content `findings[]` block into a brick-wall stderr
 *  block. Each finding gets a labelled vector + observed/threshold lines
 *  so a human reader can trace which check fired. */
function formatPosterFindings(findings: readonly PosterAuditFinding[]): string {
  const lines: string[] = [];
  for (const f of findings) {
    lines.push(`  [${f.vector}] ${f.file}: ${f.message}`);
    lines.push(`    -> ${f.action}`);
  }
  return lines.length > 0 ? lines.join("\n") + "\n" : "";
}

/**
 * Wire poster-audit findings into the v2 failure envelope. `publish`
 * blocks (returns "block"); `drafts create` warns to stderr and stays
 * on the happy path.
 *
 * The dominant `next_action.reason` is picked by `auditPosterContent`
 * so every blocking finding still appears in `findings[]`, and the
 * top-level `next_action` carries the most actionable remediation.
 */
function reportPosterAudit(
  audit: PosterAuditResult,
  reusePosterReason: string | undefined,
  opts: { jsonOutput: boolean; blocks: boolean },
): { outcome: "continue" | "block"; dismissed: PosterAuditFinding[] } {
  // When the caller passes `--reuse-poster=<reason>`, the session-reuse
  // finding becomes a recorded dismissal rather than a block.
  const dismissed: PosterAuditFinding[] = [];
  const blocking: PosterAuditFinding[] = [];
  for (const f of audit.findings) {
    if (f.reason === "session_reuse" && reusePosterReason) {
      dismissed.push(f);
      continue;
    }
    blocking.push(f);
  }
  if (dismissed.length > 0 && !opts.jsonOutput) {
    const lines = dismissed
      .map((d) => `  [dismissed:reuse_poster] ${d.file}: ${d.message} — reason: ${reusePosterReason}`)
      .join("\n");
    process.stderr.write(`Poster reuse dismissed:\n${lines}\n`);
  }
  if (blocking.length === 0) return { outcome: "continue", dismissed };
  if (!opts.blocks) {
    // Non-blocking warn (drafts create) — surface findings on stderr so
    // an agent or human iterating sees the same text the publish path
    // would brick-wall on. The `--json` caller folds the findings into
    // its own response document; keep stderr noise off in that mode.
    if (!opts.jsonOutput) {
      process.stderr.write("Poster content warnings (non-blocking):\n");
      process.stderr.write(formatPosterFindings(blocking));
    }
    return { outcome: "continue", dismissed };
  }
  // Blocking path: publish gets the v2 failure envelope.
  const dominantReason = audit.dominantReason ?? "too_small";
  const dominantFile = audit.dominantFile ?? blocking[0]!.file;
  const next_action: Record<string, unknown> = {
    action: "fix_poster",
    reason: dominantReason,
  };
  if (audit.floor) {
    next_action.floor = audit.floor;
  }
  const envelope: FailureEnvelope = {
    status: "failure",
    code: "poster_slop",
    message: `Poster rejected: ${blocking.length} finding${blocking.length === 1 ? "" : "s"}.`,
    next_action: next_action as FailureEnvelope["next_action"],
    exit_code: EXIT.general,
    file: dominantFile,
    findings: blocking,
  };
  emitError(envelope, {
    jsonOutput: opts.jsonOutput,
    humanText: `Poster rejected (${blocking.length} finding${blocking.length === 1 ? "" : "s"}):\n${formatPosterFindings(blocking)}`,
  });
  return { outcome: "block", dismissed };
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

  rejectRemovedFlags(parsed);
  const reusePosterReason = readReusePosterReason(parsed);

  // Schema validation
  const rawPayload = await readEventDraftDataFile(eventJsonPath);
  const validation = validateEventDraftData(rawPayload);

  if (!validation.ok) {
    emitSchemaInvalid({
      file: eventJsonPath,
      findings: validation.findings,
      jsonOutput,
      extra: { valid: false },
    });
    return null;
  }

  const eventData = validation.data!;
  const apiUrl = env.api_url;

  // Resolve every poster path once — reading bytes + sha256 — so the
  // poster-content audit and the upload step share a single read.
  const resolved = await resolveMediaFiles(primaryMedia, extraMedia);

  // Poster-content audit (file-size floor, placeholder hash, dimension
  // floor, aspect ratio, intra-session reuse). `publish` blocks; `drafts
  // create` warns. The session-reuse vector reads the persistent
  // recent-hash log; failure to read it falls through to "no recent
  // hashes" so the publish path never wedges on log IO.
  const recentHashes = await readRecentPosterHashes();
  const posterAudit = await auditPosterContent(resolved, {
    recentHashes,
    reusePosterReason,
  });
  const posterReport = reportPosterAudit(posterAudit, reusePosterReason, {
    jsonOutput,
    blocks: opts.auditBlocks,
  });
  if (posterReport.outcome === "block") {
    return null;
  }

  if (dryRun) {
    const dryRunAudit = auditEventDraftData(eventData);
    if (reportFindings(dryRunAudit.findings, { jsonOutput, blocks: opts.auditBlocks }) === "block") {
      return null;
    }
    const summary = {
      status: "success" as const,
      code: "dry_run_valid" as const,
      dry_run: true as const,
      valid: true,
      event_json: eventJsonPath,
      primary_media: primaryMedia,
      extra_media_count: extraMedia.length,
      title: eventData.title,
      venue: eventData.venue_name,
      api_url: env.api_url,
      audit: buildAuditSummary({ findings: dryRunAudit.findings }),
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
  if (reportFindings(allFindings, { jsonOutput, blocks: opts.auditBlocks }) === "block") {
    return null;
  }
  // `findings` on the return value is the full audit set; callers format
  // it into the summary card + JSON output. On `publish` this only flows
  // when `findings` is empty (any finding blocks); on `drafts create` it
  // flows with the warnings attached.
  const findings: AuditFinding[] = allFindings;

  // The primary poster has already been read+hashed by the poster
  // audit; reuse its bytes for the backend's `(user, poster_sha256)`
  // active-draft dedupe and for the upload step (no second disk read).
  const primaryResolved = resolved.find((r) => r.isPrimary)!;
  const primary = { bytes: primaryResolved.bytes, sha256Hex: primaryResolved.sha256Hex };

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

  // Record the primary poster's hash to the persistent session log so a
  // later invocation can detect reuse. Best-effort — the helper swallows
  // IO errors; we don't want a state-dir hiccup to fail a successful
  // publish.
  await recordPostAuditSession(resolved);

  return {
    draftId: draft.id,
    eventData,
    apiUrl,
    token,
    findings,
    checkWarnings,
  };
}
