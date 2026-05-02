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
  computeEmbedCoverage,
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
import {
  formatCheckWarnings,
  formatCreateDryRun,
  formatPosterFindings,
  currentStyles,
} from "../lib/render";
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
  /** Always empty on the success path — any blocking audit finding
   * fails the gate before the result is built. Kept on the result so
   * the JSON envelope's `audit.findings` shape stays stable. */
  findings: AuditFinding[];
  /** Warn-tier audit findings — surfaced in the success envelope and
   * to stderr, but they do not block the operation. */
  advisories: AuditFinding[];
  /** Network-probe warnings (embed liveness couldn't complete, venue-check
   * unreachable). NOT audit findings — transient network issues surface
   * here for visibility but never gate the operation. */
  checkWarnings: AuditFinding[];
  /** True when the backend's `(user, primary_poster_sha256)` partial unique
   * index dedup-collided and we reused an existing draft instead of
   * inserting a new row. `drafts create` flips this into the success
   * envelope as `code:"draft_reused"` + `created_new:false` so retries
   * are observably idempotent without the agent having to inspect a
   * progress event. */
  collided: boolean;
  /** Always empty on the success path — any poster finding blocks
   * before the result is built. Kept on the result so the JSON
   * envelope's `poster_findings` shape stays stable. */
  posterFindings: PosterAuditFinding[];
};

export type AuditSummary = {
  pass: boolean;
  findings: AuditFinding[];
  /** Warn-tier findings: surface in the envelope and stderr, but they
   * do not block exit. Always populated, even on success. */
  advisories: AuditFinding[];
};

export function buildAuditSummary(args: {
  findings: AuditFinding[];
  advisories?: AuditFinding[];
}): AuditSummary {
  return {
    pass: args.findings.length === 0,
    findings: args.findings,
    advisories: args.advisories ?? [],
  };
}

/** Surface warn-tier findings without blocking. Prints to stderr in
 * the human path; JSON consumers read `advisories[]` from the
 * envelope (populated separately by each command). */
export function reportAdvisories(
  advisories: AuditFinding[],
  opts: { jsonOutput: boolean },
): void {
  if (advisories.length === 0) return;
  if (opts.jsonOutput) return;
  const count = advisories.length;
  process.stderr.write(
    `Advisory: ${count} finding${count === 1 ? "" : "s"} (publish proceeds; review for follow-up).\n${formatAuditFindings(advisories)}`,
  );
}

// Audit gate shared across `events publish`, `drafts create`,
// `drafts edit --set`, and `drafts lint`. Blocking findings fail the
// gate; warn-tier advisories do not block but should be surfaced via
// `reportAdvisories` separately. Strict-flag parsing rejects
// `--allow-warnings` / `--force` / `--dismiss-*` before the audit
// even runs.
export function reportAuditFindings(
  findings: AuditFinding[],
  opts: { jsonOutput: boolean },
): "continue" | "block" {
  if (findings.length === 0) return "continue";
  const count = findings.length;
  const envelope: FailureEnvelope = {
    status: "failure",
    code: "audit_blocking",
    message: `Audit blocked: ${count} finding${count === 1 ? "" : "s"}. Resolve them and re-run.`,
    next_action: { action: "fix_audit" },
    exit_code: EXIT.general,
    audit_pass: false,
    findings,
  };
  emitError(envelope, {
    jsonOutput: opts.jsonOutput,
    humanText: `${formatAuditFindings(findings)}Fix the finding(s) above to proceed. For music-specific gates (embeds, performers, entities) on non-music events, declare \`is_music_event: false\` in the event JSON instead.\n`,
  });
  return "block";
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

// Wire poster-audit findings into the v2 failure envelope. Every
// audit-running surface blocks on any poster finding — there is no
// per-invocation dismissal channel.
function reportPosterAudit(
  audit: PosterAuditResult,
  opts: { jsonOutput: boolean },
): "continue" | "block" {
  const blocking = audit.findings;
  if (blocking.length === 0) return "continue";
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
    humanText: `Poster rejected (${blocking.length} finding${blocking.length === 1 ? "" : "s"}):\n${formatPosterFindings(blocking, currentStyles())}`,
  });
  return "block";
}

export async function runCreateAndUpload(
  parsed: ReturnType<typeof parseArgv>,
  env: ResolvedEnv,
  opts: {
    commandName: "events publish" | "drafts create";
    draftStatus?: string;
  },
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
  const posterOutcome = reportPosterAudit(posterAudit, { jsonOutput });
  if (posterOutcome === "block") {
    return null;
  }

  if (dryRun) {
    // Dry-run is the local preview of the live gate, so it must run
    // every audit a real `events publish` / `drafts create` runs —
    // including embed-URL liveness probes. Without this a fabricated
    // Spotify ID could pass `--dry-run --json` with `publishable: true`
    // and only fail on the actual publish, defeating the preview.
    const [dryRunAudit, dryRunLiveness] = await Promise.all([
      Promise.resolve(auditEventDraftData(eventData)),
      auditEmbedUrlLiveness(eventData),
    ]);
    const allDryRunFindings = [
      ...dryRunAudit.findings,
      ...dryRunLiveness.findings,
    ];
    const allDryRunAdvisories = [
      ...dryRunAudit.advisories,
      ...dryRunLiveness.advisories,
    ];
    if (reportAuditFindings(allDryRunFindings, { jsonOutput }) === "block") {
      return null;
    }
    reportAdvisories(allDryRunAdvisories, { jsonOutput });
    // The blocking gate passed — warn-tier advisories are surfaced
    // separately via `reportAdvisories` and ride along on the JSON
    // envelope as `audit.advisories[]`.
    const auditSummary = buildAuditSummary({
      findings: allDryRunFindings,
      advisories: allDryRunAdvisories,
    });
    const summary = buildDryRunEnvelope("drafts.create", {
      valid: true,
      event_json: eventJsonPath,
      primary_media: primaryMedia,
      extra_media_count: extraMedia.length,
      title: eventData.title,
      venue: eventData.venue_name,
      api_url: env.api_url,
      audit: auditSummary,
      poster_findings: [],
      publishable: true,
      embed_coverage: computeEmbedCoverage(eventData),
    });
    if (jsonOutput) {
      stdout.write(`${JSON.stringify(summary)}\n`);
    } else {
      stdout.write(
        formatCreateDryRun({
          eventJsonPath,
          title: String(summary.title ?? ""),
          venue: String(summary.venue ?? ""),
          primaryMedia,
          extraCount: extraMedia.length,
          apiUrl: String(summary.api_url ?? env.api_url),
          styles: currentStyles(),
        }),
      );
    }
    return null;
  }

  const token = await ensureAuthenticatedToken(env, parsed);

  const audit = auditEventDraftData(eventData);
  // Venue check (Places API) and embed URL liveness (oEmbed / HEAD probes)
  // are independent network-bound checks; run them concurrently so the
  // publish hot path pays the slower of the two, not their sum.
  // Liveness runs unconditionally — every audit-running live surface
  // probes embeds. Both venue and liveness produce only `findings[]`
  // now (no warning tier); `checkWarnings` carries Places-API
  // transients only and stays informational.
  const [venueCheck, liveness] = await Promise.all([
    checkVenueWithPlaces(
      eventData.venue_name,
      eventData.venue_city,
      apiUrl,
      token,
    ),
    auditEmbedUrlLiveness(eventData),
  ]);
  const allFindings = [
    ...audit.findings,
    ...venueCheck.findings,
    ...liveness.findings,
  ];
  const allAdvisories = [...audit.advisories, ...liveness.advisories];
  // Only Places-API transients surface as `check_warnings[]`; embed
  // liveness transients are blocking findings, not warnings.
  const checkWarnings: AuditFinding[] = [...venueCheck.warnings];
  if (checkWarnings.length > 0 && !jsonOutput) {
    process.stderr.write(formatCheckWarnings(checkWarnings, currentStyles()));
  }
  if (reportAuditFindings(allFindings, { jsonOutput }) === "block") {
    return null;
  }
  reportAdvisories(allAdvisories, { jsonOutput });
  // The audit gate above is the last writer of `findings`; on the
  // success path callers always observe an empty array.
  const findings: AuditFinding[] = [];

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
    advisories: allAdvisories,
    checkWarnings,
    collided,
    posterFindings: [],
  };
}
