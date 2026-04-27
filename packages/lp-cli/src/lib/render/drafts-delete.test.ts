import { describe, expect, it } from "bun:test";

import {
  formatDraftAlreadyAbsent,
  formatDraftDeleted,
  formatDraftSingleDryRun,
  formatDraftsBatchDeleted,
  formatDraftsBatchDryRun,
  type BatchDeleteTarget,
} from "./drafts-delete";
import { makeStyles } from "./styles";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

const targets: BatchDeleteTarget[] = [
  { id: "id-a", status: "failed", title: "Cancelled show", updated_at: "2026-04-20T10:00:00.000Z" },
  { id: "id-b", status: "failed", title: null, updated_at: "2026-04-21T10:00:00.000Z" },
];

describe("drafts-delete views (monochrome)", () => {
  it("formatDraftDeleted reports the id", () => {
    expect(formatDraftDeleted("draft-1", STYLES_OFF)).toBe("Deleted draft draft-1.\n");
  });

  it("formatDraftAlreadyAbsent labels no-op", () => {
    expect(formatDraftAlreadyAbsent("draft-1", STYLES_OFF)).toBe(
      "Draft draft-1 already absent (no-op).\n",
    );
  });

  it("formatDraftSingleDryRun previews the action", () => {
    expect(formatDraftSingleDryRun("draft-1", STYLES_OFF)).toBe(
      "Dry run — would delete draft draft-1.\n",
    );
  });

  it("formatDraftsBatchDryRun lists each target with date and title", () => {
    const out = formatDraftsBatchDryRun("failed", "24h", targets, STYLES_OFF);
    expect(out).toContain("Dry run — would delete 2 drafts matching status=failed, older-than=24h.");
    expect(out).toContain("id-a");
    expect(out).toContain("\"Cancelled show\"");
    expect(out).toContain("id-b");
  });

  it("formatDraftsBatchDeleted reports counts and the skipped line only when nonzero", () => {
    const all = formatDraftsBatchDeleted("failed", undefined, 3, 1, STYLES_OFF);
    expect(all).toContain("Deleted 3 drafts matching status=failed.");
    expect(all).toContain("Skipped 1 (already absent).");

    const noSkip = formatDraftsBatchDeleted("ready", undefined, 1, 0, STYLES_OFF);
    expect(noSkip).toContain("Deleted 1 draft matching status=ready.");
    expect(noSkip).not.toContain("Skipped");
  });
});

describe("drafts-delete views (color tripwires)", () => {
  it("each formatter emits ANSI when styles enabled", () => {
    expect(formatDraftDeleted("x", STYLES_ON)).toContain("\x1b[");
    expect(formatDraftAlreadyAbsent("x", STYLES_ON)).toContain("\x1b[");
    expect(formatDraftSingleDryRun("x", STYLES_ON)).toContain("\x1b[");
    expect(formatDraftsBatchDryRun("ready", undefined, targets, STYLES_ON)).toContain("\x1b[");
    expect(formatDraftsBatchDeleted("ready", undefined, 1, 0, STYLES_ON)).toContain("\x1b[");
  });
});
