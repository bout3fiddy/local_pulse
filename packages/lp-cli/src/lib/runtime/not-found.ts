import { EXIT } from "../../docs/flags";
import { emitError, type FailureEnvelope } from "../emit";
import { currentStyles, formatHumanEventNotFoundBlock } from "../render";

export type ReportNotFoundOptions = {
  jsonOutput: boolean;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};

export function reportEventNotFound(
  posterId: string,
  options: ReportNotFoundOptions,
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
    humanText: formatHumanEventNotFoundBlock(posterId, currentStyles()),
    stdout: options.stdout,
    stderr: options.stderr,
  });
}
