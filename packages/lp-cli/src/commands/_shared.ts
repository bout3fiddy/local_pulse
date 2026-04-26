import { stdout } from "node:process";

import { EXIT } from "../docs/flags";
import {
  hasOption,
  type ResolvedEnv,
  type parseArgv,
} from "../lib/runtime";
import { buildDryRunEnvelope, emitError, emitProgress, emitSchemaInvalid, type FailureEnvelope } from "../lib/emit";
import { ensureAuthenticatedToken } from "../lib/auth";
import {
  auditEmbedUrlLiveness,
  auditEventDraftData,
  auditPosterContent,
  checkVenueWithPlaces,
  computeEventHash,
  formatAuditFindings,
  readRecentPosterHashes,
  recordPostAuditSession,
  resolvePosterFile,
  type AuditFinding,
  type PosterAuditFinding,
  type PosterAuditResult,
  type ResolvedPosterFile,
} from "../lib/audit";
import { validateEventDraftData, type EventDraftData } from "@localpulse/api-contracts";
import {
  readEventInputFile,
  validateEventInput,
} from "../lib/schema/event-input";
import { mapInputToWire } from "../lib/wire/event-input-to-wire";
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
  /** True when the backend's `(user, primary_poster_sha256)` partial unique
   * index dedup-collided and we reused an existing draft instead of
   * inserting a new row. `drafts create` flips this into the success
   * envelope as `code:"draft_reused"` + `created_new:false` so retries
   * are observably idempotent without the agent having to inspect a
   * progress event. */
  collided: boolean;
  /** Non-blocking poster-content findings (size/dimension/aspect/
   * placeholder/reuse). On `publish` poster findings always block, so
   * this list is empty there; on `drafts create` callers fold these
   * into the success envelope so `--json` callers see the same warnings
   * the human path writes to stderr. */
  posterFindings: PosterAuditFinding[];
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

function reportFindings(
  findings: AuditFinding[],
  opts: { jsonOutput: boolean; blocks: boolean },
): "continue" | "block" {
  if (findings.length === 0) return "continue";
  if (opts.blocks) {
    const count = findings.length;
    // Avoid the word "publish" in the message — `events publish
    // --dry-run` reaches this branch without an in-flight publish, and
    // the older "Audit blocked publish:" wording trips agents that
    // branch on `code` and read the message as confirmation that a
    // commit was attempted (Bugbot-flagged).
    const envelope: FailureEnvelope = {
      status: "failure",
      code: "audit_blocking",
      message: `Audit blocked: ${count} finding${count === 1 ? "" : "s"}. Publish is not available until they're resolved.`,
      next_action: { action: "fix_audit" },
      exit_code: EXIT.general,
      audit_pass: false,
      findings,
    };
    emitError(envelope, {
      jsonOutput: opts.jsonOutput,
      humanText: `${formatAuditFindings(findings)}Fix the finding(s) above to unblock publish. For music-specific gates (embeds, performers, entities) on non-music events, declare \`is_music_event: false\` in the event JSON instead.\n`,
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
 * WP-05 removed the `--reuse-poster=<reason>` waiver, so every poster
 * finding (including session reuse) is treated uniformly: block on
 * `publish`, warn on `drafts create`. There is no per-invocation
 * dismissal channel.
 */
function reportPosterAudit(
  audit: PosterAuditResult,
  opts: { jsonOutput: boolean; blocks: boolean },
): "continue" | "block" {
  const blocking = audit.findings;
  if (blocking.length === 0) return "continue";
  if (!opts.blocks) {
    // Non-blocking warn (drafts create) — surface findings on stderr
    // for the human path. In `--json` mode the caller (`runDraftsCreate`)
    // folds `posterFindings` from `CreateAndUploadResult` into the
    // success envelope so machine readers don't lose the warning.
    if (!opts.jsonOutput) {
      process.stderr.write("Poster content warnings (non-blocking):\n");
      process.stderr.write(formatPosterFindings(blocking));
    }
    return "continue";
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
  return "block";
}

export async function runCreateAndUpload(
  parsed: ReturnType<typeof parseArgv>,
  env: ResolvedEnv,
  opts: { commandName: "events publish" | "drafts create"; auditBlocks: boolean; draftStatus?: string },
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

  // Two-stage validation: the input schema enforces the three-slot
  // description shape (parse-time slot+sentence caps); the wire schema
  // re-runs after mapping so its `superRefine` cross-field rules fire
  // (cancel/sold-out/postpone exclusivity), which the input schema's
  // `.omit().extend()` chain does not inherit.
  const rawPayload = await readEventInputFile(eventJsonPath);
  const inputValidation = validateEventInput(rawPayload);
  if (!inputValidation.ok) {
    emitSchemaInvalid({
      file: eventJsonPath,
      findings: inputValidation.findings,
      jsonOutput,
      extra: { valid: false },
    });
    return null;
  }

  const eventData: EventDraftData = mapInputToWire(inputValidation.data!);
  const wireValidation = validateEventDraftData(eventData);
  if (!wireValidation.ok) {
    emitSchemaInvalid({
      file: eventJsonPath,
      findings: wireValidation.findings,
      jsonOutput,
      extra: { valid: false },
    });
    return null;
  }
  const apiUrl = env.api_url;

  // Resolve every poster path once — reading bytes + sha256 — so the
  // poster-content audit and the upload step share a single read.
  const resolved = await resolveMediaFiles(primaryMedia, extraMedia);

  // Poster-content audit (file-size floor, placeholder hash, dimension
  // floor, aspect ratio, intra-session reuse). `publish` blocks; `drafts
  // create` warns. The session-reuse vector reads the persistent
  // recent-hash log; failure to read it falls through to "no recent
  // hashes" so the publish path never wedges on log IO. `eventHash` ties
  // the prior log entry to the event it was published against so a retry
  // of the same `event.json` + poster is not blocked here — the backend's
  // `(user_email, primary_poster_sha256)` collision-reuse path handles
  // retry idempotency.
  const eventHash = computeEventHash(eventData);
  const recentHashes = await readRecentPosterHashes();
  const posterAudit = await auditPosterContent(resolved, {
    recentHashes,
    eventHash,
  });
  const posterOutcome = reportPosterAudit(posterAudit, {
    jsonOutput,
    blocks: opts.auditBlocks,
  });
  if (posterOutcome === "block") {
    return null;
  }

  if (dryRun) {
    const dryRunAudit = auditEventDraftData(eventData);
    if (reportFindings(dryRunAudit.findings, { jsonOutput, blocks: opts.auditBlocks }) === "block") {
      return null;
    }
    const auditSummary = buildAuditSummary({ findings: dryRunAudit.findings });
    // Poster findings on `drafts create` (auditBlocks=false) are
    // non-blocking but `publish` would still reject them. Surface them
    // in the dry-run envelope so `--json` callers see the same warning
    // the human-mode stderr block writes, AND fold them into
    // `publishable` so a too-small/placeholder poster never reports
    // `publishable: true`.
    const dryRunPosterFindings = opts.auditBlocks ? [] : posterAudit.findings;
    const summary = buildDryRunEnvelope("drafts.create", {
      valid: true,
      event_json: eventJsonPath,
      primary_media: primaryMedia,
      extra_media_count: extraMedia.length,
      title: eventData.title,
      venue: eventData.venue_name,
      api_url: env.api_url,
      audit: auditSummary,
      poster_findings: dryRunPosterFindings,
      publishable: auditSummary.pass && dryRunPosterFindings.length === 0,
    });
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
  // publish. `eventHash` is stored alongside so a retry against the same
  // event.json is recognised as a retry, not a fresh reuse.
  await recordPostAuditSession(resolved, eventHash);

  return {
    draftId: draft.id,
    eventData,
    apiUrl,
    token,
    findings,
    checkWarnings,
    collided,
    // Non-blocking-only: on `publish` (auditBlocks=true) poster findings
    // would have already blocked above, so this list is empty there.
    posterFindings: opts.auditBlocks ? [] : posterAudit.findings,
  };
}
