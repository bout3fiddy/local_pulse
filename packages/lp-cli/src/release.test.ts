import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { beforeAll, describe, expect, it } from "bun:test";

const PACKAGE_ROOT = new URL("..", import.meta.url).pathname;
const STAGING_DIR = join(PACKAGE_ROOT, "dist", "release");

describe("prepare-release", () => {
  beforeAll(() => {
    const result = Bun.spawnSync({
      cmd: ["bun", "run", "scripts/prepare-release.ts"],
      cwd: PACKAGE_ROOT,
      stdout: "pipe",
      stderr: "pipe",
    });
    if (result.exitCode !== 0) {
      throw new Error(
        `prepare-release failed (exit ${result.exitCode}): ${new TextDecoder().decode(result.stderr)}`,
      );
    }
  });

  it("writes a publish manifest with no workspace dependencies", async () => {
    const manifest = JSON.parse(await readFile(join(STAGING_DIR, "package.json"), "utf-8"));
    expect(manifest.name).toBe("@localpulse/cli");
    expect(manifest.bin).toEqual({ localpulse: "./localpulse.js" });
    expect(manifest.dependencies).toEqual({ zod: expect.any(String) });
    expect(manifest.dependencies).not.toHaveProperty("@localpulse/api-contracts");
    const serialized = JSON.stringify(manifest);
    expect(serialized).not.toContain("workspace:");
    expect(serialized).not.toContain("@localpulse/api-contracts");
  });

  it("produces a runnable bundle with the workspace contracts inlined", async () => {
    const bundlePath = join(STAGING_DIR, "localpulse.js");
    const bundle = await readFile(bundlePath, "utf-8");
    expect(bundle).not.toContain('from "@localpulse/api-contracts"');
    expect(bundle).toContain("Local Pulse draft quality charter");

    const result = Bun.spawnSync({
      cmd: ["bun", bundlePath, "--version"],
      stdout: "pipe",
      stderr: "pipe",
    });
    expect(result.exitCode).toBe(0);
    const version = new TextDecoder().decode(result.stdout).trim();
    expect(version).toMatch(/^\d+\.\d+\.\d+$/);
  });
});
