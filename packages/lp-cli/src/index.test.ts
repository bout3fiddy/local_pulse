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

describe("lp", () => {
  it("shows root help with expected commands", () => {
    const { exitCode, stdout } = runCli("--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("ingest");
    expect(stdout).toContain("search");
    expect(stdout).toContain("auth");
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

  it("shows ingest help with domain flags and research", () => {
    const { exitCode, stdout } = runCli("ingest", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--performers");
    expect(stdout).toContain("--genre");
    expect(stdout).toContain("--socials");
    expect(stdout).toContain("--organizer");
    expect(stdout).toContain("--price");
    expect(stdout).toContain("--urls");
    expect(stdout).toContain("--date");
    expect(stdout).toContain("--dry-run");
    expect(stdout).toContain("--research");
    expect(stdout).toContain("--generate-skeleton");
    expect(stdout).not.toContain("--draft-id");
    expect(stdout).not.toContain("--primary-media-type");
    expect(stdout).not.toContain("--primary-sort-order");
    expect(stdout).not.toContain("--batch");
    expect(stdout).not.toContain("--concurrency");
    expect(stdout).not.toContain("--venue-city");
    expect(stdout).not.toContain("--venue-place-id");
  });

  it("shows search help with --date instead of --time", () => {
    const { exitCode, stdout } = runCli("search", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--date");
    expect(stdout).toContain("--city");
    expect(stdout).not.toContain("--time");
  });

  it("shows auth help", () => {
    const { exitCode, stdout } = runCli("auth", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("login");
    expect(stdout).toContain("logout");
  });

  it("shows auth login help", () => {
    const { exitCode, stdout } = runCli("auth", "login", "--help");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("--token");
    expect(stdout).toContain("--api-url");
  });

  it("rejects unknown commands", () => {
    const { exitCode, stderr } = runCli("bogus");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Unknown command: bogus");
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
    expect(skeleton.performers).toBeDefined();
    expect(skeleton.event).toBeDefined();
    expect(skeleton.venue).toBeDefined();
    expect(skeleton.organizer).toBeDefined();
  });

  it("rejects --research with flat stitch flags", async () => {
    const researchFile = join(tmpdir(), `lp-test-${Date.now()}.json`);
    await writeFile(researchFile, JSON.stringify({ performers: [{ name: "Test" }] }));

    const { exitCode, stderr } = runCli("ingest", "poster.jpg", "--research", researchFile, "--performers", "DJ Nobu");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("mutually exclusive");
  });

  it("validates research payload from file with --dry-run", async () => {
    const researchFile = join(tmpdir(), `lp-test-${Date.now()}.json`);
    await writeFile(researchFile, JSON.stringify({
      performers: [{ name: "DJ Nobu", genre: "techno" }],
      event: { title: "Test Night" },
    }));

    const { exitCode, stdout } = runCli("ingest", "../../README.md", "--research", researchFile, "--dry-run");
    expect(exitCode).toBe(0);
    expect(stdout).toContain("Dry run passed");
  });

  it("rejects invalid research payload", async () => {
    const researchFile = join(tmpdir(), `lp-test-${Date.now()}.json`);
    await writeFile(researchFile, JSON.stringify({ performers: "not-an-array" }));

    const { exitCode, stderr } = runCli("ingest", "../../README.md", "--research", researchFile, "--dry-run");
    expect(exitCode).toBe(1);
    expect(stderr).toContain("Invalid research payload");
  });
});
