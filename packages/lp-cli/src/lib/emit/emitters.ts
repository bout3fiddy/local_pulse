import { getJsonOutput } from "../runtime/output-mode";
import { formatNextActionProse } from "../render/next-action";
import type { EmitErrorOptions, FailureEnvelope } from "./types";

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
