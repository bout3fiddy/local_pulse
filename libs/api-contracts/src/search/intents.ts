/**
 * Single source of truth for every `time_intent` enum across MCP, REST, and CLI.
 */
import { z } from "zod";

/** The full set of time intents that exist anywhere in the system. */
export const TIME_INTENT_IDS = ["today", "weekend", "upcoming"] as const;
export type TimeIntentId = (typeof TIME_INTENT_IDS)[number];

/** Which wire surfaces a given intent is exposed on. */
export type TimeIntentSurface = "public" | "cli" | "mcp";

export interface TimeIntentSpec {
  readonly id: TimeIntentId;
  readonly surfaces: readonly TimeIntentSurface[];
  readonly notes: string;
}

export const TIME_INTENTS: readonly TimeIntentSpec[] = [
  {
    id: "today",
    surfaces: ["public", "cli", "mcp"],
    notes: "Events starting today in the caller-supplied timezone.",
  },
  {
    id: "weekend",
    surfaces: ["public", "cli", "mcp"],
    notes: "Events on Saturday/Sunday in the caller-supplied timezone.",
  },
  {
    id: "upcoming",
    surfaces: ["public", "cli", "mcp"],
    notes: "All upcoming events from now onwards.",
  },
] as const;

export const PUBLIC_TIME_INTENTS = [
  "today",
  "weekend",
  "upcoming",
] as const satisfies readonly TimeIntentId[];
export const CLI_TIME_INTENTS = [
  "today",
  "weekend",
  "upcoming",
] as const satisfies readonly TimeIntentId[];
export const MCP_TIME_INTENTS = [
  "today",
  "weekend",
  "upcoming",
] as const satisfies readonly TimeIntentId[];

export type PublicTimeIntent = (typeof PUBLIC_TIME_INTENTS)[number];
export type CliTimeIntent = (typeof CLI_TIME_INTENTS)[number];
export type McpTimeIntent = (typeof MCP_TIME_INTENTS)[number];

/** Zod enum for a given surface. */
export const PublicTimeIntentSchema = z.enum(PUBLIC_TIME_INTENTS);
export const CliTimeIntentSchema = z.enum(CLI_TIME_INTENTS);
export const McpTimeIntentSchema = z.enum(MCP_TIME_INTENTS);
