/**
 * Agent Skills Discovery — RFC v0.2.0.
 *
 * Routes:
 *   - `GET /.well-known/agent-skills/index.json`      — skills index.
 *   - `GET /.well-known/agent-skills/:slug/SKILL.md`  — a single SKILL body.
 *
 * Bodies are static module-level strings; sha256 digests are computed
 * once at module load so fetchers can verify the body they receive.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../../app/createApp";
import { getSettings } from "../../../config/env";
import { sha256Hex } from "../../../services/publish/hash";
import { toAbsoluteUrl } from "../../../services/seo/url";
import { simpleError } from "../../../shared/error-responses";

import { buildSkillBodies } from "./skill-content";

const AGENT_SKILLS_CACHE_CONTROL = "public, max-age=3600";
const SKILL_SCHEMA_URL = "https://agentskills.io/schemas/v0.2.0/index.json";

export interface AgentSkill {
  readonly slug: string;
  readonly name: string;
  readonly type: string;
  readonly description: string;
  readonly body: string;
  readonly sha256: string;
}

function defineSkill(
  input: Omit<AgentSkill, "sha256">,
): AgentSkill {
  return { ...input, sha256: sha256Hex(input.body) };
}

// Skill bodies are generated from constants (CLI version, MCP tool ids,
// audit categories, embed allowlist, exit codes, capability-manifest URLs).
// Compute once at module load using the configured site URL so the
// `Link`-header-discoverable digest stays deterministic per deploy.
const SKILL_BODIES = buildSkillBodies(getSettings().services.siteUrl);

export const AGENT_SKILLS: readonly AgentSkill[] = [
  defineSkill({
    slug: "localpulse-overview",
    name: "localpulse-overview",
    type: "agent-skill",
    description:
      "What Local Pulse offers and how an agent should navigate its read (MCP) and write (CLI) surfaces.",
    body: SKILL_BODIES.overview,
  }),
  defineSkill({
    slug: "search-events",
    name: "search-events",
    type: "agent-skill",
    description:
      "Search public Local Pulse events over MCP and receive compact cards with frontend URLs.",
    body: SKILL_BODIES.search,
  }),
  defineSkill({
    slug: "publish-draft",
    name: "publish-draft",
    type: "agent-skill",
    description:
      "Create and publish a structured Local Pulse event draft via the localpulse CLI.",
    body: SKILL_BODIES.publish,
  }),
];

export interface AgentSkillsIndex {
  readonly $schema: string;
  readonly skills: ReadonlyArray<{
    readonly name: string;
    readonly type: string;
    readonly description: string;
    readonly url: string;
    readonly sha256: string;
  }>;
}

export function buildAgentSkillsIndex(siteUrl: string): AgentSkillsIndex {
  return {
    $schema: SKILL_SCHEMA_URL,
    skills: AGENT_SKILLS.map((skill) => ({
      name: skill.name,
      type: skill.type,
      description: skill.description,
      url: toAbsoluteUrl(
        `/.well-known/agent-skills/${skill.slug}/SKILL.md`,
        siteUrl,
      ),
      sha256: skill.sha256,
    })),
  };
}

export function registerAgentSkillsRoutes(app: Hono<AppEnv>): void {
  app.get("/.well-known/agent-skills/index.json", (c) => {
    c.header("Cache-Control", AGENT_SKILLS_CACHE_CONTROL);
    return c.json(buildAgentSkillsIndex(getSettings().services.siteUrl));
  });

  app.get("/.well-known/agent-skills/:slug/SKILL.md", (c) => {
    const skill = AGENT_SKILLS.find((s) => s.slug === c.req.param("slug"));
    if (!skill) return c.json(simpleError("Not found"), 404);
    return new Response(skill.body, {
      status: 200,
      headers: {
        "Content-Type": "text/markdown; charset=utf-8",
        "Cache-Control": AGENT_SKILLS_CACHE_CONTROL,
      },
    });
  });
}
