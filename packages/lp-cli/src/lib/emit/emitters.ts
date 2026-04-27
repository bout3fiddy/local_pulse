// Stdout / stderr writers for the four canonical emit paths:
//   - emitError       — terminal failure envelope (stdout JSON / stderr prose)
//   - emitSchemaInvalid — schema_invalid envelope built from ValidationFinding[]
//   - emitProgress    — non-terminal progress event (stderr only)
//   - emitWarning     — warning-prefixed progress event (stderr only)

import type { ValidationFinding } from "@localpulse/api-contracts";

import { EXIT } from "../../docs/flags";
import { getJsonOutput } from "../runtime/output-mode";
import { annotateFindings } from "../audit/schema-finding-actions";
import { formatNextActionProse } from "../render/next-action";
import type {
  DryRunTarget,
  EmitErrorOptions,
  FailureEnvelope,
  NextAction,
  SuccessEnvelope,
} from "./types";

export function emitError(
  envelope: FailureEnvelope,
  options: EmitErrorOptions,
): void {
  const stdoutStream = options.stdout ?? process.stdout;
  const stderrStream = options.stderr ?? process.stderr;
  if (options.jsonOutput) {
    stdoutStream.write(`${JSON.stringify(envelope)}\n`);
  } else {
    stderrStream.write(options.humanText ?? formatNextActionProse(envelope));
  }
  process.exitCode = envelope.exit_code;
}

/** Emit a `schema_invalid` envelope for a failed `EventDraftData` validation.
 *  Shared between `_shared.ts#runCreateAndUpload` and `drafts.ts#runDraftsLint`.
 *  Each finding carries its own `next_action` (`fix_input`, `target_field`,
 *  optional `charter_section`) so agents can drive per-field repair. The
 *  top-level `next_action` mirrors the first finding. */
export function emitSchemaInvalid(params: {
  file: string;
  findings: ValidationFinding[];
  jsonOutput: boolean;
  extra?: Record<string, unknown>;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
}): void {
  const { file, findings, jsonOutput, extra, stdout, stderr } = params;
  const annotated = annotateFindings(findings);
  const humanLines = [`Event JSON failed validation: ${file}\n`];
  for (const finding of annotated) {
    humanLines.push(`  ${finding.field}: ${finding.message}\n`);
    if (finding.action) humanLines.push(`    -> ${finding.action}\n`);
  }
  const firstField = annotated[0]?.field ?? "unknown";
  const firstSection = annotated[0]?.next_action?.charter_section;
  const topAction: NextAction = {
    action: "fix_input",
    target_field: firstField,
    ...(firstSection ? { charter_section: firstSection } : {}),
  };
  emitError(
    {
      ...extra,
      status: "failure",
      code: "schema_invalid",
      // Always client-side schema validation by construction — the `"read"`
      // and `"server"` stages are emitted by direct `emitError` calls
      // (drafts-lint file-read error and `promoteValidationIssues`
      // respectively), never through this helper.
      stage: "schema",
      message: `Event JSON failed validation: ${file}`,
      next_action: topAction,
      exit_code: EXIT.general,
      file,
      findings: annotated,
    },
    { jsonOutput, humanText: humanLines.join(""), stdout, stderr },
  );
}

/**
 * Write a structured progress event to stderr when `--json` is active,
 * or a plain human line otherwise. The JSON form uses `event:` as the
 * discriminator to keep it distinct from the success/failure envelope
 * taxonomy on stdout. Non-terminal events never carry `status` or
 * `next_action` — they describe progress, not outcomes.
 *
 * `opts.jsonOutput` defaults to `getJsonOutput()` so helpers that run
 * before a specific command handler (config / credentials loaders) can
 * call `emitProgress` without threading the flag through.
 */
export function emitProgress(
  event: string,
  data: Record<string, unknown> = {},
  opts: {
    jsonOutput?: boolean;
    humanText?: string;
    stderr?: NodeJS.WritableStream;
  } = {},
): void {
  const jsonOutput = opts.jsonOutput ?? getJsonOutput();
  const stderrStream = opts.stderr ?? process.stderr;
  if (jsonOutput) {
    stderrStream.write(`${JSON.stringify({ event, ...data })}\n`);
    return;
  }
  stderrStream.write(opts.humanText ?? `${event}\n`);
}

/**
 * Build a `code: "dry_run_valid"` success envelope. All four dry-run
 * call sites (publish/create pre-upload validation in `_shared.ts`,
 * drafts edit, events edit, drafts delete) emit the same skeleton —
 * `{ status, code, dry_run, target, …payload }` — so threading the
 * payload through one builder keeps the envelope shape coherent and
 * keeps the `target` discriminator typed.
 */
export function buildDryRunEnvelope(
  target: DryRunTarget,
  payload: Record<string, unknown>,
): SuccessEnvelope {
  return {
    status: "success",
    code: "dry_run_valid",
    dry_run: true,
    target,
    ...payload,
  };
}

/**
 * Warning counterpart to `emitProgress`. Events get a `warning.` prefix
 * so downstream filters can distinguish progress from warnings, and the
 * human-text default becomes `Warning: <event>`. Used by config /
 * credentials / pending-device loaders that can't emit a canonical
 * failure envelope (they run before the command handler) but must still
 * surface a structured signal in JSON mode.
 */
export function emitWarning(
  event: string,
  data: Record<string, unknown> = {},
  opts: {
    jsonOutput?: boolean;
    humanText?: string;
    stderr?: NodeJS.WritableStream;
  } = {},
): void {
  emitProgress(`warning.${event}`, data, {
    ...opts,
    humanText: opts.humanText ?? `Warning: ${event}\n`,
  });
}
