import { afterEach, describe, expect, it } from "bun:test";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname } from "node:path";

import { deleteConfig, getConfigPath, loadConfig, resolveEnvContext, saveConfig } from "./config";

const ORIGINAL_ENV = { ...process.env };

afterEach(async () => {
  process.env = { ...ORIGINAL_ENV };
  await deleteConfig().catch(() => undefined);
});

describe("loadConfig", () => {
  it("returns empty object when no config file exists", async () => {
    const config = await loadConfig();
    expect(config).toEqual({});
  });

  it("reads api_url from config file", async () => {
    await saveConfig({ api_url: "http://localhost:9000" });
    const config = await loadConfig();
    expect(config.api_url).toBe("http://localhost:9000");
  });

  it("warns and returns empty on corrupt JSON", async () => {
    const path = getConfigPath();
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, "not-valid-json{{{", "utf8");

    const chunks: string[] = [];
    const original = process.stderr.write.bind(process.stderr);
    process.stderr.write = ((chunk: unknown) => {
      chunks.push(String(chunk));
      return true;
    }) as typeof process.stderr.write;

    try {
      const config = await loadConfig();
      expect(config).toEqual({});
      expect(chunks.join("")).toContain("corrupted");
    } finally {
      process.stderr.write = original;
    }
  });

  it("warns and returns empty when config is not an object", async () => {
    const path = getConfigPath();
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, JSON.stringify([1, 2, 3]), "utf8");

    const chunks: string[] = [];
    const original = process.stderr.write.bind(process.stderr);
    process.stderr.write = ((chunk: unknown) => {
      chunks.push(String(chunk));
      return true;
    }) as typeof process.stderr.write;

    try {
      const config = await loadConfig();
      expect(config).toEqual({});
      expect(chunks.join("")).toContain("not a JSON object");
    } finally {
      process.stderr.write = original;
    }
  });
});

describe("saveConfig and deleteConfig", () => {
  it("round-trips config through save and load", async () => {
    await saveConfig({ api_url: "http://localhost:8000" });
    const config = await loadConfig();
    expect(config.api_url).toBe("http://localhost:8000");
  });

  it("deleteConfig removes the file", async () => {
    await saveConfig({ api_url: "http://localhost:8000" });
    expect(await deleteConfig()).toBe(true);
    expect(await loadConfig()).toEqual({});
  });

  it("deleteConfig returns false when no file exists", async () => {
    expect(await deleteConfig()).toBe(false);
  });
});

describe("resolveEnvContext", () => {
  it("defaults to production when no config or env", async () => {
    delete process.env.LP_API_URL;
    const env = await resolveEnvContext();
    expect(env.api_url).toBe("https://localpulse.nl");
    expect(env.auth_optional).toBe(false);
  });

  it("uses config api_url when set to localhost", async () => {
    delete process.env.LP_API_URL;
    await saveConfig({ api_url: "http://localhost:8000" });
    const env = await resolveEnvContext();
    expect(env.api_url).toBe("http://localhost:8000");
    expect(env.auth_optional).toBe(true);
  });

  it("auth_optional is false for non-local config URL", async () => {
    delete process.env.LP_API_URL;
    await saveConfig({ api_url: "https://staging.localpulse.nl" });
    const env = await resolveEnvContext();
    expect(env.api_url).toBe("https://staging.localpulse.nl");
    expect(env.auth_optional).toBe(false);
  });

  it("LP_API_URL overrides config", async () => {
    process.env.LP_API_URL = "http://custom:7777";
    await saveConfig({ api_url: "http://localhost:8000" });
    const env = await resolveEnvContext();
    expect(env.api_url).toBe("http://custom:7777");
  });

  it("LP_API_URL to localhost sets auth_optional", async () => {
    process.env.LP_API_URL = "http://localhost:9999";
    const env = await resolveEnvContext();
    expect(env.auth_optional).toBe(true);
  });
});
