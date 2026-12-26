import { EXIT_CODES, GLOBAL_FLAGS } from "./flags";
import type { Command } from "./types";

/**
 * Structured metadata for the read-only `localpulse` CLI.
 * Consumed by `--help`, `/dev` devdocs, and `buildAgentReference()`.
 */

export const CITIES_COMMAND: Command = {
  id: "cities",
  label: "Cities",
  summary: "List cities in the catalog with upcoming event counts and feed URLs",
  usage: "localpulse cities [options]",
  flags: [
    { name: "--json", description: "Output structured JSON" },
    {
      name: "--quiet",
      description: "Print one city slug per line (short form: `-q`).",
    },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: "localpulse cities" },
    { command: "localpulse cities --json" },
    { command: "localpulse cities --quiet" },
  ],
};

export const EVENTS_PARENT_COMMAND: Command = {
  id: "events",
  label: "Events",
  summary: "List and inspect upcoming events in the catalog",
  usage: "localpulse events <list|show> [options]",
  subcommands: ["events.list", "events.show"],
  examples: [
    { command: "localpulse events list --city amsterdam" },
    { command: "localpulse events list --city utrecht --free --limit 100" },
    { command: "localpulse events show <poster_id>" },
  ],
};

export const EVENTS_LIST_COMMAND: Command = {
  id: "events.list",
  parentId: "events",
  label: "List",
  navLabel: "List",
  summary: "List upcoming structured events with optional filters",
  usage: "localpulse events list [options]",
  flags: [
    { name: "--city", value: "<city>", description: "Filter by city name or slug" },
    { name: "--kind", value: "<type>", description: "Filter by event_type (e.g. concert, club)" },
    { name: "--free", description: "Only show free events" },
    { name: "--date-from", value: "<iso>", description: "Lower bound ISO date/datetime (e.g. 2026-05-01)" },
    { name: "--date-to", value: "<iso>", description: "Upper bound ISO date/datetime (e.g. 2026-05-31)" },
    { name: "--limit", value: "<n>", description: "Results per page (1-1000, default 50)" },
    { name: "--offset", value: "<n>", description: "SQL offset (>= 0, default 0)" },
    { name: "--json", description: "Output structured JSON" },
    {
      name: "--quiet",
      description: "Print one poster_id per line (short form: `-q`).",
    },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: "localpulse events list" },
    { command: "localpulse events list --city amsterdam --limit 200" },
    { command: "localpulse events list --city rotterdam --kind concert --free" },
    { command: "localpulse events list --date-from 2026-05-01 --date-to 2026-05-07 --json" },
    { command: "localpulse events list --city amsterdam --offset 50 --limit 50 --quiet" },
  ],
};

export const EVENTS_SHOW_COMMAND: Command = {
  id: "events.show",
  parentId: "events",
  label: "Show",
  navLabel: "Show",
  summary: "Inspect full structured details for one event",
  usage: "localpulse events show <poster_id> [options]",
  args: [
    { name: "poster_id", required: true, description: "Poster UUID of the event" },
  ],
  flags: [
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: "localpulse events show <poster_id>" },
    { command: "localpulse events show <poster_id> --json" },
  ],
};

export const CONFIG_PARENT_COMMAND: Command = {
  id: "config",
  label: "Config",
  summary: "View and change CLI configuration (API URL)",
  usage: "localpulse config [set api-url <url> | reset]",
  subcommands: ["config.set", "config.reset"],
  flags: [
    { name: "--json", description: "Output structured JSON" },
    { name: "--help", description: "Show this help" },
  ],
  examples: [
    { command: "localpulse config" },
    { command: "localpulse config set api-url http://localhost:8000" },
    { command: "localpulse config reset" },
    { command: "localpulse config --json" },
  ],
};

export const CONFIG_SET_COMMAND: Command = {
  id: "config.set",
  parentId: "config",
  label: "Set API URL",
  navLabel: "Set",
  summary: "Set the API base URL",
  usage: "localpulse config set api-url <url>",
  args: [
    { name: "api-url", required: true, description: 'Literal keyword "api-url".' },
    { name: "url", required: true, description: "New API base URL." },
  ],
  examples: [
    { command: "localpulse config set api-url http://localhost:8000" },
    { command: "localpulse config set api-url https://localpulse.nl" },
  ],
};

export const CONFIG_RESET_COMMAND: Command = {
  id: "config.reset",
  parentId: "config",
  label: "Reset",
  navLabel: "Reset",
  summary: "Reset config to defaults (https://localpulse.nl)",
  usage: "localpulse config reset",
  examples: [{ command: "localpulse config reset" }],
};

export const ROOT_COMMAND: Command = {
  id: "root",
  label: "localpulse",
  summary: "Local Pulse CLI — read-only local-events data catalog client",
  usage: "localpulse <command> [options]",
  flags: GLOBAL_FLAGS,
  examples: [
    { command: "localpulse cities" },
    { command: "localpulse events list --city amsterdam" },
    { command: "localpulse events show <poster_id>" },
    { command: "localpulse config" },
  ],
};

export const TOP_LEVEL_COMMANDS: Command[] = [
  CITIES_COMMAND,
  EVENTS_PARENT_COMMAND,
  CONFIG_PARENT_COMMAND,
];

export const COMMANDS: Command[] = [
  ROOT_COMMAND,
  CITIES_COMMAND,
  EVENTS_PARENT_COMMAND,
  EVENTS_LIST_COMMAND,
  EVENTS_SHOW_COMMAND,
  CONFIG_PARENT_COMMAND,
  CONFIG_SET_COMMAND,
  CONFIG_RESET_COMMAND,
];

export const CLI_COMMANDS = COMMANDS;

const COMMAND_BY_ID: Record<string, Command> = Object.fromEntries(
  COMMANDS.map((c) => [c.id, c] as const),
);

export function commandById(id: string): Command {
  const cmd = COMMAND_BY_ID[id];
  if (!cmd) throw new Error(`Unknown command id: ${id}`);
  return cmd;
}

export function maybeCommandById(id: string): Command | undefined {
  return COMMAND_BY_ID[id];
}

export function commandsSupportingJson(): Command[] {
  return COMMANDS.filter((c) =>
    (c.flags ?? []).some((f) => f.name === "--json"),
  );
}

export { EXIT_CODES, GLOBAL_FLAGS };
