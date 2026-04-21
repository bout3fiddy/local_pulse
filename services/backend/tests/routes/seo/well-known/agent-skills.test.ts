/**
 * Agent Skills Discovery (RFC v0.2.0) — index + SKILL.md routes.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import {
  AGENT_SKILL_CATALOG,
  buildAgentSkills,
  buildAgentSkillsIndex,
  registerAgentSkillsRoutes,
} from "../../../../src/routes/seo/well-known/agent-skills";
import { sha256Hex } from "../../../../src/services/publish/hash";

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "https://localpulse.nl",
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
  });
});

describe("buildAgentSkillsIndex", () => {
  test("$schema + one entry per registered skill", () => {
    const index = buildAgentSkillsIndex("https://localpulse.nl");
    expect(typeof index.$schema).toBe("string");
    expect(index.$schema.length).toBeGreaterThan(0);
    expect(index.skills).toHaveLength(AGENT_SKILL_CATALOG.length);
    expect(index.skills.map((s) => s.name)).toEqual(
      AGENT_SKILL_CATALOG.map((s) => s.name),
    );
  });

  test("each entry has url + matching sha256 of its body", () => {
    const skills = buildAgentSkills("https://localpulse.nl");
    const index = buildAgentSkillsIndex("https://localpulse.nl");
    for (let i = 0; i < skills.length; i++) {
      const skill = skills[i]!;
      const entry = index.skills[i]!;
      expect(entry.url).toBe(
        `https://localpulse.nl/.well-known/agent-skills/${skill.slug}/SKILL.md`,
      );
      expect(entry.sha256).toBe(sha256Hex(skill.body));
      expect(entry.type).toBe("agent-skill");
      expect(entry.description.length).toBeGreaterThan(0);
    }
  });

  test("digests track siteUrl — served body at URL X hashes to the index entry at URL X", async () => {
    // Regression for an earlier module-level cache: SKILL_BODIES were
    // frozen at import time so if siteUrl changed between import and
    // request, the index URL and the served body came from different
    // siteUrls and their sha256s no longer matched.
    for (const siteUrl of ["https://localpulse.nl", "https://staging.example.test"]) {
      setEnv({ SITE_URL: siteUrl });
      const app = new Hono<AppEnv>();
      registerAgentSkillsRoutes(app);
      const indexRes = await app.request(
        "/.well-known/agent-skills/index.json",
      );
      const indexBody = (await indexRes.json()) as {
        skills: Array<{ sha256: string; url: string }>;
      };
      for (const entry of indexBody.skills) {
        expect(entry.url.startsWith(siteUrl)).toBe(true);
        const pathname = new URL(entry.url).pathname;
        const bodyRes = await app.request(pathname);
        const body = await bodyRes.text();
        expect(sha256Hex(body)).toBe(entry.sha256);
        expect(body).toContain(siteUrl);
      }
    }
  });
});

describe("GET /.well-known/agent-skills/index.json", () => {
  test("serves JSON 200 with skills array", async () => {
    const app = new Hono<AppEnv>();
    registerAgentSkillsRoutes(app);
    const res = await app.request("/.well-known/agent-skills/index.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = (await res.json()) as {
      $schema: string;
      skills: Array<{ name: string; sha256: string; url: string }>;
    };
    expect(body.$schema).toMatch(/^https?:\/\//);
    expect(body.skills.length).toBeGreaterThan(0);
  });
});

describe("GET /.well-known/agent-skills/:slug/SKILL.md", () => {
  test("serves markdown body whose sha256 matches the index entry", async () => {
    const app = new Hono<AppEnv>();
    registerAgentSkillsRoutes(app);

    const indexRes = await app.request("/.well-known/agent-skills/index.json");
    const indexBody = (await indexRes.json()) as {
      skills: Array<{ name: string; sha256: string; url: string }>;
    };

    for (const entry of indexBody.skills) {
      const pathname = new URL(entry.url).pathname;
      const res = await app.request(pathname);
      expect(res.status).toBe(200);
      const ct = res.headers.get("Content-Type") ?? "";
      expect(ct).toContain("text/markdown");
      expect(ct).toContain("variant=GFM");
      const body = await res.text();
      expect(sha256Hex(body)).toBe(entry.sha256);
    }
  });

  test("returns 404 JSON for an unknown slug", async () => {
    const app = new Hono<AppEnv>();
    registerAgentSkillsRoutes(app);
    const res = await app.request(
      "/.well-known/agent-skills/does-not-exist/SKILL.md",
    );
    expect(res.status).toBe(404);
    expect(res.headers.get("Content-Type")).toContain("application/json");
  });
});
