import { writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { describe, expect, it } from "bun:test";

import { validateEventDraftData } from "./lib/event-draft-data";

const cwd = new URL("..", import.meta.url).pathname;

function runCli(...args: string[]): { exitCode: number; stdout: string; stderr: string } {
  const result = Bun.spawnSync({
    cmd: ["bun", "run", "src/index.ts", ...args],
    cwd,
    stdout: "pipe",
    stderr: "pipe",
  });

  return {
    exitCode: result.exitCode,
    stdout: new TextDecoder().decode(result.stdout),
    stderr: new TextDecoder().decode(result.stderr),
  };
}

const VALID_EVENT_PAYLOAD = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: ["dabke", "techno", "energetic"],
  description: "The dabketechno phenomenon returns.",
  description_paragraphs: ["Body para one.", "Body para two."],
  performers: ["Omar Souleyman"],
  lineup_text: "Featuring Omar Souleyman.",
  ticketing_url: "https://example.com/tickets",
  pricing: { free: false, amount: 18, currency: "EUR" },
  embed_urls: [
    {
      url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak",
      platform: "spotify",
    },
  ],
  is_cancelled: false,
  is_sold_out: false,
  is_postponed: false,
  event_datetime_ranges: [
    { start: "2026-05-21T20:00:00+02:00", stop: "2026-05-21T23:00:00+02:00" },
  ],
};

async function writeEventJson(payload: unknown): Promise<string> {
  const file = join(tmpdir(), `lp-event-${Date.now()}-${Math.random().toString(36).slice(2)}.json`);
  await writeFile(file, JSON.stringify(payload));
  return file;
}

describe("localpulse", () => {
  it("shows root help with expected commands and quick start", () => {
    const { exitCode, stdout } = runCli("--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("ingest");
    expect(stdout).toContain("search");
    expect(stdout).toContain("auth");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Quick start:");
    // Old flags must be gone:
    expect(stdout).not.toContain("--research");
  });

  it("shows version", () => {
    const { exitCode, stdout } = runCli("--version");
    expect(exitCode).toBe(0);
    expect(stdout.trim()).toMatch(/^\d+\.\d+\.\d+$/);
  });

  it("shows ingest help with new positional JSON usage", () => {
    const { exitCode, stdout } = runCli("ingest", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("event.json");
    expect(stdout).toContain("poster.jpg");
    expect(stdout).toContain("event_datetime_ranges");
    expect(stdout).toContain("--dry-run");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Examples:");
    // Old flags must be gone:
    expect(stdout).not.toContain("--research");
    expect(stdout).not.toContain("--generate-skeleton");
    expect(stdout).not.toContain("--featured");
    expect(stdout).not.toContain("--google-place-id");
  });

  it("shows search help with --date, --all, --json, and examples", () => {
    const { exitCode, stdout } = runCli("search", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--date");
    expect(stdout).toContain("--city");
    expect(stdout).toContain("--all");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("upcoming");
    expect(stdout).toContain("Examples:");
  });

  it("shows auth help with examples", () => {
    const { exitCode, stdout } = runCli("auth", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("login");
    expect(stdout).toContain("logout");
    expect(stdout).toContain("Examples:");
  });

  it("shows drafts help with --status and examples", () => {
    const { exitCode, stdout } = runCli("drafts", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--status");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Examples:");
  });

  it("rejects unknown commands", () => {
    const { exitCode, stderr } = runCli("bogus");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown command: bogus");
  });

  it("requires both event JSON and a poster file", () => {
    const { exitCode, stderr } = runCli("ingest", "event.json");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Usage:");
  });

  it("requires a query for search", () => {
    const { exitCode, stderr } = runCli("search");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Search query is required");
  });

  it("validates an EventDraftData payload via the JS schema", () => {
    const validation = validateEventDraftData(VALID_EVENT_PAYLOAD);
    expect(validation.ok).toBe(true);
    expect(validation.data?.title).toBe("Omar Souleyman");
  });

  it("rejects an EventDraftData payload missing required fields", () => {
    const validation = validateEventDraftData({ title: "" });
    expect(validation.ok).toBe(false);
    expect(validation.findings.some((f) => f.field === "title")).toBe(true);
    expect(validation.findings.some((f) => f.field === "venue_name")).toBe(true);
    expect(validation.findings.some((f) => f.field === "event_datetime_ranges")).toBe(true);
  });

  it("dry-runs a valid event JSON without uploading", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_PAYLOAD);
    const { exitCode, stdout } = runCli("ingest", eventFile, "../../README.md", "--dry-run");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("Dry run passed");
    expect(stdout).toContain("Title:  Omar Souleyman");
    expect(stdout).toContain("Venue:  Melkweg");
  });

  it("outputs structured dry-run JSON when --json is set", async () => {
    const eventFile = await writeEventJson(VALID_EVENT_PAYLOAD);
    const { exitCode, stdout } = runCli(
      "ingest",
      eventFile,
      "../../README.md",
      "--dry-run",
      "--json",
    );
    expect(exitCode).toBe(0);
    const result = JSON.parse(stdout);
    expect(result.dry_run).toBe(true);
    expect(result.valid).toBe(true);
    expect(result.title).toBe("Omar Souleyman");
    expect(result.venue).toBe("Melkweg");
    expect(result.extra_media_count).toBe(0);
  });

  it("rejects an invalid event JSON before any upload", async () => {
    const eventFile = await writeEventJson({ title: "missing venue" });
    const { exitCode, stderr } = runCli("ingest", eventFile, "../../README.md");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("failed validation");
  });
});
