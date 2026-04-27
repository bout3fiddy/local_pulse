// Prints a hard-stop block when a draft 404s and sets exit 6, so
// callers can return without writing to a different draft ID the
// backend happens to own.

import { EXIT } from "../../docs/flags";
import { emitError, type FailureEnvelope } from "../emit";
import {
  formatHumanDraftNotFoundBlock,
  formatHumanEventNotFoundBlock,
  makeStyles,
} from "../render";
import { getColorEnabled } from "./output-mode";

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
    humanText: formatHumanDraftNotFoundBlock(draftId, makeStyles(getColorEnabled())),
    stdout: options.stdout,
    stderr: options.stderr,
  });
}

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
    humanText: formatHumanEventNotFoundBlock(posterId, makeStyles(getColorEnabled())),
    stdout: options.stdout,
    stderr: options.stderr,
  });
}
