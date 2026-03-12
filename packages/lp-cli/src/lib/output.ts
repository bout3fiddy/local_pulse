import { CliApiError } from "./api-response";

export function printError(error: unknown): void {
  const message = error instanceof Error ? error.message : String(error);
  process.stderr.write(`Error: ${message}\n`);
}

export function exitCodeForError(error: unknown): number {
  if (error instanceof CliApiError) {
    if (error.httpStatus === 401 || error.httpStatus === 403) return 2;
    if (error.httpStatus >= 500) return 3;
    return 1;
  }
  if (error instanceof Error && error.message.includes("token")) return 2;
  return 1;
}
