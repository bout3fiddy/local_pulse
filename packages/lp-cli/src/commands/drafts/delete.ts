import { stdout } from "node:process";

import { EXIT } from "../../docs/flags";
import {
  hasOption,
  readStringOption,
  reportDraftNotFound,
  validateFlags,
  type ResolvedEnv,
  type parseArgv,
} from "../../lib/runtime";
import {
  authLoginNextAction,
  buildDryRunEnvelope,
  emitError,
  type FailureCode,
  type FailureEnvelope,
} from "../../lib/emit";
import { ensureAuthenticatedToken } from "../../lib/auth";
import {
  CliApiError,
  DRAFT_STATUSES,
  deleteDraft,
  fetchDrafts,
  type DraftStatus,
} from "../../lib/wire";
import { draftsDeleteHelp } from "../../help";
import { VALID_DRAFT_STATUSES } from "./_shared";

type DraftsDeleteNextAction =
  | {
      action: "ask_human";
      // `id_unknown` — the positional draft ID didn't match anything
      //   the user owns (mainline 404 path).
      // `usage`      — the operator passed an incompatible flag combo
      //   (rejected before the wire by argv validation).
      // `api_error`  — the server returned a non-auth, non-throttle 4xx
      //   we don't have a self-healing recipe for (400 / 422 / etc.).
      //   Bugbot-flagged: defaulting these to `id_unknown` would tell
      //   the operator their draft doesn't exist when the actual fault
      //   was a malformed request.
      reason: "id_unknown" | "usage" | "api_error";
    }
  | { action: "retry"; retry_after_seconds?: number }
  | { action: "fix_auth"; command: string }
  | { action: "skip"; reason: "already_absent" };

type DeleteOptions = {
  ifExists: boolean;
  dryRun: boolean;
  jsonOutput: boolean;
  quietOutput: boolean;
};

const DURATION_PATTERN = /^(\d+)([smhd])$/;
const DURATION_UNIT_MS: Record<string, number> = {
  s: 1_000,
  m: 60_000,
  h: 3_600_000,
  d: 86_400_000,
};

function parseOlderThan(raw: string): number {
  const match = DURATION_PATTERN.exec(raw.trim());
  if (!match) {
    throw new Error(
      `\`--older-than\` must be a duration like \`1h\`, \`24h\`, \`7d\`, or \`30m\`. Got: \`${raw}\`.`,
    );
  }
  const amount = Number(match[1]);
  const unit = match[2]!;
  return amount * DURATION_UNIT_MS[unit]!;
}

export async function runDraftsDelete(parsed: ReturnType<typeof parseArgv>, env: ResolvedEnv): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsDeleteHelp());
    return;
  }
  validateFlags(parsed, "drafts/delete", "drafts delete");

  const draftId = parsed.positionals[0]?.trim() || undefined;
  const statusFilter = readStringOption(parsed, "status");
  const olderThanRaw = readStringOption(parsed, "older-than");
  const ifExists = hasOption(parsed, "if-exists");
  const dryRun = hasOption(parsed, "dry-run");
  const jsonOutput = hasOption(parsed, "json");
  const quietOutput = !jsonOutput && hasOption(parsed, "quiet");

  if (draftId && statusFilter) {
    throw new Error(
      "Pass either <draft_id> or `--status <s>`, not both. The positional ID names a specific draft; `--status` selects a batch.",
    );
  }
  if (olderThanRaw && !statusFilter) {
    throw new Error(
      "`--older-than` requires `--status`. Combine them, e.g. `localpulse drafts delete --status failed --older-than 24h`.",
    );
  }
  if (!draftId && !statusFilter) {
    throw new Error(
      "Usage: localpulse drafts delete <draft_id> | --status <uploading|processing|ready|failed> [--older-than <duration>] [--if-exists] [--dry-run]",
    );
  }
  if (statusFilter && !VALID_DRAFT_STATUSES.has(statusFilter)) {
    const allowed = DRAFT_STATUSES.map((s) => `\`${s}\``).join(", ");
    throw new Error(`\`--status\` must be one of: ${allowed}.`);
  }

  const apiUrl = env.api_url;
  const token = await ensureAuthenticatedToken(env, parsed);

  if (statusFilter) {
    await runDraftsBatchDelete(apiUrl, token, {
      status: statusFilter as DraftStatus,
      olderThanRaw,
      ifExists,
      dryRun,
      jsonOutput,
      quietOutput,
    });
    return;
  }

  await runDraftsSingleDelete(apiUrl, token, draftId!, {
    ifExists,
    dryRun,
    jsonOutput,
    quietOutput,
  });
}

async function runDraftsSingleDelete(
  apiUrl: string,
  token: string,
  draftId: string,
  opts: DeleteOptions,
): Promise<void> {
  const { ifExists, dryRun, jsonOutput, quietOutput } = opts;

  if (dryRun) {
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify(
          buildDryRunEnvelope("drafts.delete", { would_delete: [{ id: draftId }] }),
        )}\n`,
      );
    } else if (quietOutput) {
      stdout.write(`${draftId}\n`);
    } else {
      stdout.write(`Dry run — would delete draft ${draftId}.\n`);
    }
    return;
  }

  try {
    await deleteDraft(apiUrl, token, draftId);
  } catch (err) {
    if (err instanceof CliApiError) {
      if (err.httpStatus === 404) {
        if (ifExists) {
          emitDraftAlreadyAbsent(draftId, { jsonOutput, quietOutput });
          return;
        }
        reportDraftNotFound(draftId, { jsonOutput });
        return;
      }
      emitDeleteApiError(err, draftId, jsonOutput);
      return;
    }
    throw err;
  }

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({ status: "success", code: "draft_deleted", deleted: draftId, api_url: apiUrl })}\n`,
    );
  } else if (quietOutput) {
    stdout.write(`${draftId}\n`);
  } else {
    stdout.write(`Deleted draft ${draftId}.\n`);
  }
}

async function runDraftsBatchDelete(
  apiUrl: string,
  token: string,
  opts: DeleteOptions & { status: DraftStatus; olderThanRaw?: string },
): Promise<void> {
  // `ifExists` is the single-delete tolerance toggle; batch mode below
  // absorbs 404s unconditionally because the selector phrasing makes
  // "already absent" indistinguishable from "we just deleted it."
  const { status, olderThanRaw, dryRun, jsonOutput, quietOutput } = opts;
  const olderThanMs = olderThanRaw ? parseOlderThan(olderThanRaw) : null;
  const cutoff = olderThanMs !== null ? Date.now() - olderThanMs : null;

  const candidates = await fetchDrafts(apiUrl, token, status);
  const selected = cutoff === null
    ? candidates
    : candidates.filter((d) => Date.parse(d.updated_at) <= cutoff);

  const targets = selected.map((d) => ({
    id: d.id,
    status: d.status,
    title: d.metadata?.event_title ?? null,
    updated_at: d.updated_at,
  }));

  if (dryRun) {
    if (jsonOutput) {
      stdout.write(
        `${JSON.stringify(
          buildDryRunEnvelope("drafts.delete", {
            selector: { status, ...(olderThanRaw ? { older_than: olderThanRaw } : {}) },
            would_delete: targets,
          }),
        )}\n`,
      );
    } else if (quietOutput) {
      for (const t of targets) stdout.write(`${t.id}\n`);
    } else {
      stdout.write(
        `Dry run — would delete ${targets.length} draft${targets.length === 1 ? "" : "s"} matching status=${status}${olderThanRaw ? `, older-than=${olderThanRaw}` : ""}.\n`,
      );
      for (const t of targets) {
        stdout.write(`  ${t.id}  ${t.updated_at}  ${t.title ? `"${t.title}"` : ""}\n`);
      }
    }
    return;
  }

  const deleted: string[] = [];
  const skipped: Array<{ id: string; reason: "already_absent" }> = [];
  for (const target of targets) {
    try {
      await deleteDraft(apiUrl, token, target.id);
      deleted.push(target.id);
    } catch (err) {
      if (err instanceof CliApiError && err.httpStatus === 404) {
        // Batch semantics: a 404 between the candidate fetch and the
        // delete call means another caller already removed the draft
        // (concurrent tooling, a previous run that bailed mid-batch,
        // …). The selector intent — "delete all drafts matching X" —
        // is satisfied either way; skip and keep going so the
        // partial-state summary still reports `deleted` and `skipped`
        // counts. Returning here would abandon remaining targets and
        // hide the rows that were already deleted by this run.
        skipped.push({ id: target.id, reason: "already_absent" });
        continue;
      }
      if (err instanceof CliApiError) {
        // Mid-batch failure on a non-404 response (transient 5xx,
        // expired token, throttle, …). Bail the batch but surface what
        // we already deleted/skipped so a caller (human or agent) can
        // resume without double-processing rows. Bugbot-flagged: the
        // older `emitDeleteApiError` + `return` path discarded
        // `deleted[]` / `skipped[]` and an agent retry would replay
        // already-removed IDs.
        emitBatchDeletePartialFailure({
          err,
          failedAt: target.id,
          deleted,
          skipped,
          selector: {
            status,
            ...(olderThanRaw ? { older_than: olderThanRaw } : {}),
          },
          jsonOutput,
          quietOutput,
        });
        return;
      }
      throw err;
    }
  }

  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        status: "success",
        code: "drafts_batch_deleted",
        selector: { status, ...(olderThanRaw ? { older_than: olderThanRaw } : {}) },
        deleted,
        skipped,
        deleted_count: deleted.length,
        skipped_count: skipped.length,
      })}\n`,
    );
    return;
  }
  if (quietOutput) {
    for (const id of deleted) stdout.write(`${id}\n`);
    return;
  }
  stdout.write(
    `Deleted ${deleted.length} draft${deleted.length === 1 ? "" : "s"} matching status=${status}${olderThanRaw ? `, older-than=${olderThanRaw}` : ""}.\n`,
  );
  if (skipped.length > 0) {
    stdout.write(`Skipped ${skipped.length} (already absent).\n`);
  }
}

function emitDraftAlreadyAbsent(
  draftId: string,
  opts: Pick<DeleteOptions, "jsonOutput" | "quietOutput">,
): void {
  const { jsonOutput, quietOutput } = opts;
  if (jsonOutput) {
    stdout.write(
      `${JSON.stringify({
        status: "success",
        code: "draft_already_absent",
        draft_id: draftId,
        next_action: { action: "skip", reason: "already_absent" },
      })}\n`,
    );
    return;
  }
  if (quietOutput) {
    stdout.write(`${draftId}\n`);
    return;
  }
  stdout.write(`Draft ${draftId} already absent (no-op).\n`);
}

/**
 * Mid-batch failure envelope for `drafts delete --status=...`. Carries
 * the partial `deleted` / `skipped` accumulator so a caller resuming
 * after a transient 5xx / 401 / 429 can replay only what's missing.
 *
 * Reuses `emitDeleteApiError`'s `next_action` mapping (auth → fix_auth,
 * server/throttle → retry, other → ask_human) so the resume hint
 * matches the underlying failure class.
 */
function emitBatchDeletePartialFailure(args: {
  err: CliApiError;
  failedAt: string;
  deleted: string[];
  skipped: Array<{ id: string; reason: "already_absent" }>;
  selector: Record<string, unknown>;
  jsonOutput: boolean;
  quietOutput: boolean;
}): void {
  const { err, failedAt, deleted, skipped, selector, jsonOutput, quietOutput } = args;
  const { code, exitCode, next_action } = classifyDeleteError(err);
  const envelope: FailureEnvelope = {
    status: "failure",
    code,
    message: `Batch delete halted at draft ${failedAt} (status ${err.httpStatus}): ${err.message}. ${deleted.length} already deleted, ${skipped.length} skipped.`,
    next_action,
    exit_code: exitCode,
    http_status: err.httpStatus,
    failed_at: failedAt,
    selector,
    deleted,
    skipped,
    deleted_count: deleted.length,
    skipped_count: skipped.length,
  };
  emitError(envelope, { jsonOutput });
  if (!jsonOutput && quietOutput) {
    // `--quiet` mode echoes the IDs that DID succeed even on failure
    // so a `xargs`-style caller can mark them done.
    for (const id of deleted) stdout.write(`${id}\n`);
  }
}

/** Tuple-builder for delete-error envelopes — keeps `code` and
 *  `next_action` in sync so an agent branching on `code` (without
 *  reading `http_status`) reaches the right self-healing path. */
export function classifyDeleteError(err: CliApiError): {
  code: FailureCode;
  exitCode: number;
  next_action: DraftsDeleteNextAction;
} {
  const status = err.httpStatus;
  if (status >= 500) {
    return {
      code: "server_error_5xx",
      exitCode: EXIT.server,
      next_action: { action: "retry", retry_after_seconds: 30 },
    };
  }
  if (status === 401 || status === 403) {
    // 401/403 reaches us only after `ensureAuthenticatedToken` ran, so
    // a token was present and the server rejected it (expired /
    // revoked). The shared taxonomy reserves `auth_required` for the
    // "no token" case and uses `auth_token_invalid` for "token present
    // but rejected mid-operation" — match that so an agent dispatching
    // on `code` reaches the same recovery branch regardless of which
    // command surfaced the failure. Reuse `authLoginNextAction()` so
    // `next_action.command` stays identical across `auth status`,
    // `events publish`, and `drafts delete`.
    return {
      code: "auth_token_invalid",
      exitCode: EXIT.auth,
      next_action: authLoginNextAction() as DraftsDeleteNextAction,
    };
  }
  if (status === 429) {
    return {
      code: "rate_limited_429",
      exitCode: EXIT.general,
      next_action: { action: "retry", retry_after_seconds: 30 },
    };
  }
  return {
    code: "api_error_other",
    exitCode: EXIT.general,
    // 400 / 422 / other generic 4xx — the request itself was rejected
    // (malformed body, validation failure, …) and we don't have a
    // self-healing recipe. Reach for an operator instead of claiming
    // the draft ID is unknown.
    next_action: { action: "ask_human", reason: "api_error" },
  };
}

function emitDeleteApiError(err: CliApiError, draftId: string, jsonOutput: boolean): void {
  const { code, exitCode, next_action } = classifyDeleteError(err);
  const envelope: FailureEnvelope = {
    status: "failure",
    code,
    message: `Delete failed (status ${err.httpStatus}): ${err.message}`,
    next_action,
    exit_code: exitCode,
    http_status: err.httpStatus,
    draft_id: draftId,
  };
  emitError(envelope, { jsonOutput });
}
