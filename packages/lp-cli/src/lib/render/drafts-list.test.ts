import { describe, expect, it } from "bun:test";

import type { DraftListItem, DraftStatus } from "../wire";
import { formatDraftsList, type DraftStatusCounts } from "./drafts-list";
import { makeStyles } from "./styles";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

function draft(overrides: Partial<DraftListItem> = {}): DraftListItem {
  return {
    id: "00000000-0000-0000-0000-000000000001",
    user_id: "u-1",
    user_email: "test@example.com",
    status: "ready",
    primary_poster_url: "https://example.com/poster.jpg",
    primary_poster_sha256: "deadbeef",
    metadata: { event_title: "Test Event" },
    created_at: "2026-04-26T08:00:00.000Z",
    updated_at: "2026-04-27T09:00:00.000Z",
    error_message: null,
    ...overrides,
  } as DraftListItem;
}

const COUNTS_ZERO: DraftStatusCounts = { uploading: 0, processing: 0, ready: 0, failed: 0 };

describe("formatDraftsList", () => {
  it("renders the empty case", () => {
    expect(formatDraftsList([], COUNTS_ZERO, "https://localpulse.nl", STYLES_OFF)).toBe("No drafts.\n");
  });

  it("renders monochrome with summary line, ID, status, time, title, edit URL", () => {
    const out = formatDraftsList(
      [draft()],
      { ...COUNTS_ZERO, ready: 1 },
      "https://localpulse.nl",
      STYLES_OFF,
    );
    expect(out).toContain("Drafts: 1 total (1 ready)");
    expect(out).toContain("00000000-0000-0000-0000-000000000001");
    expect(out).toContain("ready");
    expect(out).toContain("\"Test Event\"");
    expect(out).toContain("https://localpulse.nl/publish/edit/00000000-0000-0000-0000-000000000001");
  });

  it("includes the error message line for failed drafts", () => {
    const out = formatDraftsList(
      [draft({ status: "failed" as DraftStatus, error_message: "boom" })],
      { ...COUNTS_ZERO, failed: 1 },
      "https://localpulse.nl",
      STYLES_OFF,
    );
    expect(out).toContain("Error: boom");
  });

  it("emits ANSI when styles enabled (tripwire)", () => {
    const out = formatDraftsList(
      [draft()],
      { ...COUNTS_ZERO, ready: 1 },
      "https://localpulse.nl",
      STYLES_ON,
    );
    expect(out).toContain("\x1b[");
  });
});
