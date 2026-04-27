import { stdout } from "node:process";

import { EXIT } from "../../docs/flags";
import { hasOption, readStringOption, validateFlags, type parseArgv } from "../../lib/runtime";
import {
  emitError,
  emitSchemaInvalid,
  type FailureEnvelope,
} from "../../lib/emit";
import {
  auditEmbedUrlLiveness,
  auditEventDraftData,
  auditPosterContent,
  buildSummaryCard,
  computeEmbedCoverage,
  computeEventHash,
  formatAuditFindings,
  formatSummaryCard,
  readRecentPosterHashes,
  resolvePosterFile,
  type PosterAuditFinding,
  type PosterAuditReason,
} from "../../lib/audit";
import { validateEventDraftData } from "@localpulse/api-contracts";
import {
  readEventInputFile,
  validateEventInput,
} from "../../lib/schema/event-input";
import { mapInputToWire } from "../../lib/wire/event-input-to-wire";
import { draftsLintHelp } from "../../help";

type DraftsLintNextAction =
  | { action: "fix_input"; target_field: string; charter_section?: string }
  | { action: "fix_file"; path: string; reason: "read_error" | "parse_error" }
  | {
      action: "fix_poster";
      reason: PosterAuditReason;
      floor?: { bytes?: number; width?: number; height?: number };
    };

function emitReadError(args: {
  path: string;
  err: unknown;
  jsonOutput: boolean;
  label: "" | "poster ";
}): void {
  const { path, err, jsonOutput, label } = args;
  const message = err instanceof Error ? err.message : String(err);
  const next_action: DraftsLintNextAction = {
    action: "fix_file",
    path,
    reason: "read_error",
  };
  const envelope: FailureEnvelope = {
    status: "failure",
    code: "schema_invalid",
    message: `Failed to read ${label}${path}: ${message}`,
    next_action,
    exit_code: EXIT.general,
    file: path,
    stage: "read",
    error: message,
  };
  emitError(envelope, {
    jsonOutput,
    humanText: `Failed to read ${label}${path}: ${message}\n`,
  });
}

export async function runDraftsLint(parsed: ReturnType<typeof parseArgv>): Promise<void> {
  if (hasOption(parsed, "help")) {
    stdout.write(draftsLintHelp());
    return;
  }
  validateFlags(parsed, "drafts/lint", "drafts lint");

  const path = parsed.positionals[0];
  if (!path) {
    throw new Error(
      "Usage: localpulse drafts lint <event.json>. Reads the file (or `-` for stdin), validates the schema, and runs the quality audit offline (no network).",
    );
  }

  const jsonOutput = hasOption(parsed, "json");

  let rawPayload: unknown;
  try {
    rawPayload = await readEventInputFile(path);
  } catch (err) {
    emitReadError({ path, err, jsonOutput, label: "" });
    return;
  }

  // Lint runs the WP-02 three-slot input schema first (slot shape +
  // sentence caps) and then the wire-shape audit on the mapped payload.
  // Either layer can surface findings; both pass through the same
  // `schema_invalid` / audit envelopes.
  const inputValidation = validateEventInput(rawPayload);
  if (!inputValidation.ok) {
    emitSchemaInvalid({
      file: path,
      findings: inputValidation.findings,
      jsonOutput,
    });
    return;
  }

  const eventData = mapInputToWire(inputValidation.data!);
  const wireValidation = validateEventDraftData(eventData);
  if (!wireValidation.ok) {
    emitSchemaInvalid({
      file: path,
      findings: wireValidation.findings,
      jsonOutput,
    });
    return;
  }
  const baseAudit = auditEventDraftData(eventData);
  // Liveness probes run unconditionally — there is no `--check-links`
  // opt-in (every audit-running surface gates uniformly). Tests mock
  // `globalThis.fetch` to keep the lint suite hermetic; the published
  // CLI always reaches the network.
  const livenessAudit = await auditEmbedUrlLiveness(eventData);
  const allFindings = [...baseAudit.findings, ...livenessAudit.findings];

  // Optional poster-content audit: `--poster <path>` runs the same
  // structural gate that `publish` / `drafts create` apply, offline. No
  // network — the session-reuse vector reads the local recent-hash log
  // (still a no-op if the log is missing). Pass `eventHash` so a retry
  // of the same `event.json` + poster matches the prior log entry and
  // does not surface a spurious `session_reuse` finding here that the
  // equivalent `events publish` would NOT block.
  const posterPath = readStringOption(parsed, "poster");
  let posterFindings: PosterAuditFinding[] = [];
  let posterDominantReason: PosterAuditReason | null = null;
  let posterFloor: { bytes?: number; width?: number; height?: number } | null = null;
  if (posterPath) {
    try {
      const resolved = await resolvePosterFile(posterPath, true);
      const recentHashes = await readRecentPosterHashes();
      const eventHash = computeEventHash(eventData);
      const posterAudit = await auditPosterContent([resolved], {
        recentHashes,
        eventHash,
      });
      posterFindings = posterAudit.findings;
      posterDominantReason = posterAudit.dominantReason ?? null;
      posterFloor = posterAudit.floor ?? null;
    } catch (err) {
      emitReadError({ path: posterPath, err, jsonOutput, label: "poster " });
      return;
    }
  }
  const pass = baseAudit.pass && livenessAudit.pass && posterFindings.length === 0;
  const card = buildSummaryCard(eventData, allFindings);
  const embedCoverage = computeEmbedCoverage(eventData);

  if (jsonOutput) {
    if (pass) {
      stdout.write(
        `${JSON.stringify({
          status: "success",
          code: "lint_clean",
          stage: "audit",
          file: path,
          audit_pass: true,
          findings: [],
          poster_findings: [],
          summary: card,
          embed_coverage: embedCoverage,
        })}\n`,
      );
      return;
    }
    // WP-05 / agent contract: `drafts lint` is a check command. When
    // findings exist it must emit `status: "failure"` and exit non-zero
    // so agents can dispatch on the exit code without parsing the JSON
    // body. Mirrors eslint / prettier / mypy.
    //
    // `code` and `next_action` agree on the failure surface so an agent
    // dispatching on `code` (without reading `next_action`) reaches the
    // right fix. Editorial / liveness findings → `audit_blocking` +
    // `fix_input`; poster-only findings → `poster_slop` + `fix_poster`
    // (the same pair `_shared.reportPosterAudit` uses for `events
    // publish`). Bugbot-flagged: emitting `audit_blocking` while
    // `next_action` already pointed at `fix_poster` told agents to fix
    // the JSON when only the poster file was actually wrong.
    const firstFinding = allFindings[0];
    const isPosterOnly = !firstFinding && posterFindings.length > 0;
    const next_action: DraftsLintNextAction = firstFinding
      ? { action: "fix_input", target_field: firstFinding.field }
      : {
          action: "fix_poster",
          reason: posterDominantReason ?? "too_small",
          ...(posterFloor ? { floor: posterFloor } : {}),
        };
    const envelope: FailureEnvelope = {
      status: "failure",
      code: isPosterOnly ? "poster_slop" : "audit_blocking",
      message: isPosterOnly
        ? `Lint blocked on poster: ${posterFindings.length} finding${posterFindings.length === 1 ? "" : "s"}.`
        : `Lint blocked: ${allFindings.length + posterFindings.length} finding${allFindings.length + posterFindings.length === 1 ? "" : "s"}.`,
      next_action,
      exit_code: EXIT.general,
      file: path,
      audit_pass: false,
      findings: allFindings,
      poster_findings: posterFindings,
      summary: card,
      embed_coverage: embedCoverage,
    };
    emitError(envelope, { jsonOutput: true });
    return;
  }

  stdout.write(`Lint: ${path}\n`);
  stdout.write(`Schema: valid\n`);
  stdout.write(formatSummaryCard(card));
  if (posterFindings.length > 0) {
    stdout.write(`Poster content findings (lint blocking):\n`);
    for (const f of posterFindings) {
      stdout.write(`  [${f.vector}] ${f.file}: ${f.message}\n`);
      stdout.write(`    -> ${f.action}\n`);
    }
  }
  if (pass) {
    stdout.write(`Audit: clean (liveness probes passed)\n`);
    return;
  }
  if (allFindings.length > 0) {
    stdout.write(formatAuditFindings(allFindings));
  }
  // Non-zero exit on findings so the human-text path matches the JSON
  // path (and matches every other linter on the planet).
  process.exitCode = EXIT.general;
}
