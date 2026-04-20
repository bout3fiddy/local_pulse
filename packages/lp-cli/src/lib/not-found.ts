// Prints a hard-stop block when a draft 404s and sets exit 1, so
// callers can return without writing to a different draft ID the
// backend happens to own.

export type ReportDraftNotFoundOptions = {
  jsonOutput: boolean;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};

export function reportDraftNotFound(
  draftId: string,
  options: ReportDraftNotFoundOptions,
): void {
  const stderr = options.stderr ?? process.stderr;
  const stdout = options.stdout ?? process.stdout;
  if (options.jsonOutput) {
    stdout.write(formatJsonDraftNotFoundFrame(draftId) + "\n");
  } else {
    stderr.write(formatHumanDraftNotFoundBlock(draftId));
  }
  process.exitCode = 1;
}

function formatJsonDraftNotFoundFrame(draftId: string): string {
  return JSON.stringify({
    ok: false,
    kind: "draft_not_found",
    draft_id: draftId,
    remedy:
      "Stop and ask the human to verify the draft ID. Do not substitute a different draft from `drafts list` — the user asked for this specific UUID. If the draft truly does not exist, ask whether they meant a different ID or want a new draft created.",
    exit_code: 1,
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
    "Exit code 1.",
    "",
  ].join("\n");
}
