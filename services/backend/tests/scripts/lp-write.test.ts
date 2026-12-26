import { describe, expect, test } from "bun:test";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { buildEventExample } from "@localpulse/api-contracts/docs";

import { readEventJson, requireDatabaseUrl } from "../../scripts/lp-write";

const BACKEND_ROOT = new URL("../..", import.meta.url).pathname;

function runLpWrite(
  args: string[],
  envOverrides: Record<string, string | undefined> = {},
): { exitCode: number; stdout: string; stderr: string } {
  const env = { ...process.env };
  delete env.DATABASE_URL;
  delete env.DATABASE_PUBLIC_URL;
  for (const [k, v] of Object.entries(envOverrides)) {
    if (v === undefined) delete env[k];
    else env[k] = v;
  }
  const res = Bun.spawnSync({
    cmd: ["bun", "run", "scripts/lp-write.ts", ...args],
    cwd: BACKEND_ROOT,
    stdout: "pipe",
    stderr: "pipe",
    env: env as Record<string, string>,
  });
  return {
    exitCode: res.exitCode,
    stdout: new TextDecoder().decode(res.stdout),
    stderr: new TextDecoder().decode(res.stderr),
  };
}

describe("scripts/lp-write.ts (local-only write CLI)", () => {
  test("schema prints valid JSON Schema for event input", () => {
    const { exitCode, stdout } = runLpWrite(["schema"]);
    expect(exitCode).toBe(0);
    const schema = JSON.parse(stdout) as { type: string; properties: Record<string, unknown> };
    expect(schema.type).toBe("object");
    expect(schema.properties.title).toBeDefined();
    expect(schema.properties.event_datetime_ranges).toBeDefined();
  });

  test("publish refuses to run without DATABASE_URL / DATABASE_PUBLIC_URL", () => {
    const { exitCode, stderr } = runLpWrite(["publish", "event.json", "poster.jpg"]);
    expect(exitCode).toBe(1);
    expect(stderr).toContain("DATABASE_PUBLIC_URL");
  });

  test("delete refuses to run without DATABASE_URL / DATABASE_PUBLIC_URL", () => {
    const { exitCode, stderr } = runLpWrite([
      "delete",
      "11111111-1111-4111-8111-111111111111",
    ]);
    expect(exitCode).toBe(1);
    expect(stderr).toContain("DATABASE_PUBLIC_URL");
  });

  test("the public database address wins over the private one", () => {
    const before = { ...process.env };
    try {
      process.env.DATABASE_URL = "postgres://private.internal/db";
      process.env.DATABASE_PUBLIC_URL = "postgres://public.example/db";
      requireDatabaseUrl();
      expect(process.env.DATABASE_URL).toBe("postgres://public.example/db");
    } finally {
      process.env = before;
    }
  });

  test("a structured description keeps its intro out of the paragraphs", async () => {
    const example = buildEventExample();
    const dir = await mkdtemp(join(tmpdir(), "lp-write-"));
    try {
      const file = join(dir, "event.json");
      await writeFile(file, JSON.stringify(example));
      const { intro, lineup_focus, experience_focus } = example.description;
      const event = await readEventJson(file);
      expect(event.description).toBe(intro.trim());
      expect(event.description_paragraphs).toEqual([
        lineup_focus.trim(),
        experience_focus.trim(),
      ]);
    } finally {
      await rm(dir, { recursive: true, force: true });
    }
  });
});
