import { afterEach, beforeEach, describe, expect, it } from "bun:test";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { deleteConfig, loadConfig, resolveEnvContext, saveConfig } from "./config";

let prevXdg: string | undefined;
let prevApiUrl: string | undefined;
let tempDir: string;

beforeEach(async () => {
  prevXdg = process.env.XDG_CONFIG_HOME;
  prevApiUrl = process.env.LP_API_URL;
  tempDir = await mkdtemp(join(tmpdir(), "lp-config-test-"));
  process.env.XDG_CONFIG_HOME = tempDir;
  delete process.env.LP_API_URL;
});

afterEach(async () => {
  if (prevXdg === undefined) delete process.env.XDG_CONFIG_HOME;
  else process.env.XDG_CONFIG_HOME = prevXdg;
  if (prevApiUrl === undefined) delete process.env.LP_API_URL;
  else process.env.LP_API_URL = prevApiUrl;
  await rm(tempDir, { recursive: true, force: true });
});

describe("config persistence", () => {
  it("loads empty object when missing, saves, and deletes", async () => {
    expect(await loadConfig()).toEqual({});
    await saveConfig({ api_url: "http://localhost:8000" });
    expect(await loadConfig()).toEqual({ api_url: "http://localhost:8000" });
    expect(await deleteConfig()).toBe(true);
    expect(await deleteConfig()).toBe(false);
  });
});

describe("resolveEnvContext", () => {
  it("defaults to production when no config or env", async () => {
    const env = await resolveEnvContext();
    expect(env.api_url).toBe("https://localpulse.nl");
  });

  it("uses saved config api_url when set", async () => {
    await saveConfig({ api_url: "http://localhost:8000/" });
    const env = await resolveEnvContext();
    expect(env.api_url).toBe("http://localhost:8000");
  });

  it("prefers LP_API_URL over config", async () => {
    await saveConfig({ api_url: "http://localhost:8000" });
    process.env.LP_API_URL = "http://localhost:9999/";
    const env = await resolveEnvContext();
    expect(env.api_url).toBe("http://localhost:9999");
  });
});
