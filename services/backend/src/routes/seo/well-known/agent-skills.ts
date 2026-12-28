/**
 * Agent Skills Discovery — RFC v0.2.0.
 *
 * Routes:
 *   - `GET /.well-known/agent-skills/index.json`      — skills index.
 *   - `GET /.well-known/agent-skills/:slug/SKILL.md`  — a single SKILL body.
 */

import type { Hono } from "hono";

import type { AppEnv } from "../../../app/createApp";
import { getSettings } from "../../../config/env";
import { recordAgentSurface } from "../../../services/counts/record";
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

interface SkillSpec {
  readonly slug: string;
  readonly name: string;
  readonly type: string;
  readonly description: string;
  readonly pick: (bodies: ReturnType<typeof buildSkillBodies>) => string;
}

const SKILL_SPECS: readonly SkillSpec[] = [
  {
    slug: "localpulse-overview",
    name: "localpulse-overview",
    type: "agent-skill",
    description:
      "What Local Pulse offers and how an agent navigates its read-only catalog feeds, MCP server, and CLI.",
    pick: (b) => b.overview,
  },
  {
    slug: "browse-events",
    name: "browse-events",
    type: "agent-skill",
    description:
      "List cities and structured upcoming events from the Local Pulse data catalog over MCP or JSON/ICS feeds.",
    pick: (b) => b.browse,
  },
];

export const AGENT_SKILL_CATALOG: ReadonlyArray<Omit<AgentSkill, "body" | "sha256">> =
  SKILL_SPECS.map(({ slug, name, type, description }) => ({
    slug,
    name,
    type,
    description,
  }));

const skillsBySiteUrl = new Map<string, readonly AgentSkill[]>();

export function buildAgentSkills(siteUrl: string): readonly AgentSkill[] {
  const cached = skillsBySiteUrl.get(siteUrl);
  if (cached) return cached;
  const bodies = buildSkillBodies(siteUrl);
  const skills: AgentSkill[] = SKILL_SPECS.map((spec) => {
    const body = spec.pick(bodies);
    return {
      slug: spec.slug,
      name: spec.name,
      type: spec.type,
      description: spec.description,
      body,
      sha256: sha256Hex(body),
    };
  });
  skillsBySiteUrl.set(siteUrl, skills);
  return skills;
}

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
  const skills = buildAgentSkills(siteUrl);
  return {
    $schema: SKILL_SCHEMA_URL,
    skills: skills.map((skill) => ({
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
    recordAgentSurface("agent_skills");
    c.header("Cache-Control", AGENT_SKILLS_CACHE_CONTROL);
    return c.json(buildAgentSkillsIndex(getSettings().services.siteUrl));
  });

  app.get("/.well-known/agent-skills/:slug/SKILL.md", (c) => {
    const skills = buildAgentSkills(getSettings().services.siteUrl);
    const skill = skills.find((s) => s.slug === c.req.param("slug"));
    if (!skill) return c.json(simpleError("Not found"), 404);
    return new Response(skill.body, {
      status: 200,
      headers: {
        "Content-Type": "text/markdown; charset=utf-8; variant=GFM",
        "Cache-Control": AGENT_SKILLS_CACHE_CONTROL,
      },
    });
  });
}
