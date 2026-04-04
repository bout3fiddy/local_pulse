import { writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { describe, expect, it } from "bun:test";

import { validateResearchPayload } from "./lib/research-schema";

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

describe("localpulse", () => {
  it("shows root help with expected commands and quick start", () => {
    const { exitCode, stdout } = runCli("--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("ingest");
    expect(stdout).toContain("search");
    expect(stdout).toContain("auth");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Quick start:");
    expect(stdout).not.toMatch(/^\s+directives\s/m);
    expect(stdout).not.toMatch(/^\s+event\s/m);
    expect(stdout).not.toMatch(/^\s+status\s/m);
    expect(stdout).not.toContain("--format");
    expect(stdout).not.toContain("--filter-output");
  });

  it("shows version", () => {
    const { exitCode, stdout } = runCli("--version");
    expect(exitCode).toBe(0);
    expect(stdout.trim()).toMatch(/^\d+\.\d+\.\d+$/);
  });

  it("shows ingest help with research, --json, and examples", () => {
    const { exitCode, stdout } = runCli("ingest", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--research");
    expect(stdout).toContain("--generate-skeleton");
    expect(stdout).toContain("--dry-run");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Examples:");
    expect(stdout).not.toContain("--featured");
    expect(stdout).not.toContain("--genre");
    expect(stdout).not.toContain("--socials");
    expect(stdout).not.toContain("--organizer");
    expect(stdout).not.toContain("--price");
    expect(stdout).not.toContain("--batch");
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
    expect(stdout).not.toContain("--time");
  });

  it("shows auth help with examples", () => {
    const { exitCode, stdout } = runCli("auth", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("login");
    expect(stdout).toContain("logout");
    expect(stdout).toContain("Examples:");
  });

  it("shows drafts help with --status, --json, and examples", () => {
    const { exitCode, stdout } = runCli("drafts", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--status");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Examples:");
  });

  it("shows auth login help with examples", () => {
    const { exitCode, stdout } = runCli("auth", "login", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--token");
    expect(stdout).toContain("--api-url");
    expect(stdout).toContain("--json");
    expect(stdout).toContain("Examples:");
  });

  it("rejects unknown commands", () => {
    const { exitCode, stderr } = runCli("bogus");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown command: bogus");
  });

  it("requires --research for ingest", () => {
    const { exitCode, stderr } = runCli("ingest", "poster.jpg");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("--research");
  });

  it("requires a file argument for ingest", () => {
    const { exitCode, stderr } = runCli("ingest");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Usage:");
  });

  it("requires a query for search", () => {
    const { exitCode, stderr } = runCli("search");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Search query is required");
  });

  it("outputs valid JSON from --generate-skeleton", () => {
    const { exitCode, stdout } = runCli("ingest", "--generate-skeleton");
    expect(exitCode).toBe(0);
    const skeleton = JSON.parse(stdout);
    expect(() => validateResearchPayload(skeleton)).not.toThrow();
    expect(skeleton.featured).toBeDefined();
    expect(skeleton.event).toBeDefined();
    expect(skeleton.venue).toBeDefined();
    expect(skeleton.organizer).toBeDefined();
  });

  it("validates research payload from file with --dry-run", async () => {
    const researchFile = join(tmpdir(), `lp-test-${Date.now()}.json`);
    await writeFile(researchFile, JSON.stringify({
      featured: [
        { name: "DJ Nobu", type: "DJ", genre: "techno", socials: ["https://instagram.com/djnobu"], context: "Berlin-based" },
      ],
      organizer: { name: "Dekmantel", socials: ["https://instagram.com/dekmantel"] },
      venue: { name: "Shelter", city: "Amsterdam", google_place_id: "ChIJ123" },
      event: {
        title: "Test Night",
        date: "2026-03-14T22:00:00+01:00",
        type: "club night",
        urls: ["https://ra.co/events/123", "https://example.com/event"],
        ticket_url: "https://tickets.example.com",
      },
    }));

    const { exitCode, stdout } = runCli("ingest", "../../README.md", "--research", researchFile, "--dry-run");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("Dry run passed");
  });

  it("rejects thin research payload with audit findings", async () => {
    const researchFile = join(tmpdir(), `lp-test-${Date.now()}.json`);
    await writeFile(researchFile, JSON.stringify({
      featured: [],
      event: { title: "Test" },
    }));

    const { exitCode, stderr } = runCli("ingest", "../../README.md", "--research", researchFile, "--dry-run");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("audit failed");
    expect(stderr).toContain("featured");
    expect(stderr).toContain("Fix these issues");
  });

  it("outputs structured audit findings with --json", async () => {
    const researchFile = join(tmpdir(), `lp-test-${Date.now()}.json`);
    await writeFile(researchFile, JSON.stringify({
      event: { title: "Test" },
    }));

    const { exitCode, stdout } = runCli("ingest", "../../README.md", "--research", researchFile, "--json");
    expect(exitCode).toBe(1);
    const result = JSON.parse(stdout);
    expect(result.audit_failed).toBe(true);
    expect(result.findings).toBeArray();
    expect(result.findings.length).toBeGreaterThan(0);
    expect(result.findings[0].field).toBeDefined();
    expect(result.findings[0].action).toBeDefined();
  });

  it("rejects invalid research payload", async () => {
    const researchFile = join(tmpdir(), `lp-test-${Date.now()}.json`);
    await writeFile(researchFile, JSON.stringify({ performers: "not-an-array" }));

    const { exitCode, stderr } = runCli("ingest", "../../README.md", "--research", researchFile, "--dry-run");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Invalid research payload");
  });
});
