// Prints a hard-stop block when a draft 404s and sets exit 6, so
// callers can return without writing to a different draft ID the
// backend happens to own.

import { EXIT } from "../../docs/flags";
import { emitError, type FailureEnvelope } from "../emit";

export type ReportDraftNotFoundOptions = {
  jsonOutput: boolean;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};

export function reportDraftNotFound(
  draftId: string,
  options: ReportDraftNotFoundOptions,
): void {
  const envelope: FailureEnvelope = {
    status: "failure",
    code: "draft_not_found",
    message: `Local Pulse: draft ${draftId} does not exist.`,
    next_action: { action: "ask_human", reason: "id_unknown" },
    exit_code: EXIT.not_found,
    draft_id: draftId,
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

export function reportEventNotFound(
  posterId: string,
  options: ReportDraftNotFoundOptions,
): void {
  const envelope: FailureEnvelope = {
    status: "failure",
    code: "not_found",
    message: `Local Pulse: event ${posterId} does not exist.`,
    next_action: { action: "ask_human", reason: "id_unknown" },
    exit_code: EXIT.not_found,
    poster_id: posterId,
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
    "Confirm the poster UUID with `localpulse events search <query> --json`",
    "or ask the user. Do not substitute a different event.",
    "",
    `Exit code ${EXIT.not_found}.`,
    "",
  ].join("\n");
}
