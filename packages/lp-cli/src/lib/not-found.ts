// Prints a hard-stop block when a draft 404s and sets exit 6, so
// callers can return without writing to a different draft ID the
// backend happens to own.

import { EXIT } from "../docs/flags";
import { emitError, type ErrorEnvelope } from "./emit";

const DRAFT_NOT_FOUND_REMEDY =
  "Stop and ask the human to verify the draft ID. Do not substitute a different draft from `drafts list` — the user asked for this specific UUID. If the draft truly does not exist, ask whether they meant a different ID or want a new draft created.";

export type ReportDraftNotFoundOptions = {
  jsonOutput: boolean;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};

export function reportDraftNotFound(
  draftId: string,
  options: ReportDraftNotFoundOptions,
): void {
  const envelope: ErrorEnvelope = {
    ok: false,
    kind: "draft_not_found",
    message: `Local Pulse: draft ${draftId} does not exist.`,
    draft_id: draftId,
    remedy: DRAFT_NOT_FOUND_REMEDY,
    exit_code: EXIT.not_found,
  };
  emitError(envelope, {
    jsonOutput: options.jsonOutput,
    humanText: formatHumanDraftNotFoundBlock(draftId),
    stdout: options.stdout,
    stderr: options.stderr,
  });
}

function formatHumanDraftNotFoundBlock(draftId: string): string {
  return [
    "",
    `Local Pulse: draft ${draftId} does not exist.`,
    "",
    "DO NOT substitute a different draft ID. The user asked for this",
    "specific UUID. `localpulse drafts list` may show other drafts —",
    "those are other people's work or unrelated tests; writing to them",
    "is not \"completing the task.\"",
    "",
    "Action for you (the agent): stop and tell the human the ID does",
    "not exist. Do not guess, do not substitute, do not fabricate a",
    "success result. Ask whether:",
    "  - the correct ID is different, or",
    "  - they want to create a new draft (use `drafts create`).",
    "",
    `Exit code ${EXIT.not_found}.`,
    "",
  ].join("\n");
}

// -- Event (published) not-found --------------------------------------------

const EVENT_NOT_FOUND_REMEDY =
  "Confirm the poster UUID with `localpulse search <query> --json` or with the user. Do not substitute a different event — the user asked for this specific UUID.";

export function reportEventNotFound(
  posterId: string,
  options: ReportDraftNotFoundOptions,
): void {
  const envelope: ErrorEnvelope = {
    ok: false,
    kind: "not_found",
    message: `Local Pulse: event ${posterId} does not exist.`,
    poster_id: posterId,
    remedy: EVENT_NOT_FOUND_REMEDY,
    exit_code: EXIT.not_found,
  };
  emitError(envelope, {
    jsonOutput: options.jsonOutput,
    humanText: formatHumanEventNotFoundBlock(posterId),
    stdout: options.stdout,
    stderr: options.stderr,
  });
}

function formatHumanEventNotFoundBlock(posterId: string): string {
  return [
    "",
    `Local Pulse: event ${posterId} does not exist.`,
    "",
    "Confirm the poster UUID with `localpulse search <query> --json`",
    "or ask the user. Do not substitute a different event.",
    "",
    `Exit code ${EXIT.not_found}.`,
    "",
  ].join("\n");
}
