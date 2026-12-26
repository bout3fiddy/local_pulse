/**
 * Read-only CLI devdocs data wired directly from `@localpulse/cli/docs`.
 */

import {
  buildAgentReference as buildCliAgentReference,
  CITIES_COMMAND,
  CLI_VERSION,
  COMMANDS,
  commandById,
  commandsSupportingJson,
  ENV_VARS,
  EVENTS_LIST_COMMAND,
  EVENTS_SHOW_COMMAND,
  EXIT_CODES,
  GLOBAL_FLAGS,
} from "@localpulse/cli/docs";
import type { Command } from "@localpulse/cli/docs";

import { TOOL_DOCS } from "./mcpContent";
import {
  CLI_REF_COMMAND_PREFIX,
  CLI_REF_COMMANDS_ROOT_ID,
  isNavSectionLink,
  type HowToRecipe,
  type NavItem,
  type NavSectionId,
} from "./types";

export function refCommandSectionId(commandId: string): NavSectionId {
  return `${CLI_REF_COMMAND_PREFIX}${commandId}`;
}

export function refCommandIdFromSection(sectionId: NavSectionId): string | null {
  return sectionId.startsWith(CLI_REF_COMMAND_PREFIX)
    ? sectionId.slice(CLI_REF_COMMAND_PREFIX.length)
    : null;
}

function shortCommandLabel(commandId: string): string {
  const idx = commandId.lastIndexOf(".");
  return idx === -1 ? commandId : commandId.slice(idx + 1);
}

export const REFERENCE_COMMAND_SUB_ITEMS: NavItem[] = COMMANDS.filter(
  (c) => c.id !== "root",
).map((cmd) => {
  const devdocsParentId: NavSectionId = cmd.parentId
    ? refCommandSectionId(cmd.parentId)
    : CLI_REF_COMMANDS_ROOT_ID;
  return {
    id: refCommandSectionId(cmd.id),
    label: shortCommandLabel(cmd.id),
    quadrant: "reference",
    parentId: devdocsParentId,
    depth: cmd.parentId ? 2 : 1,
  };
});

export const CLI_NAV_ITEMS: NavItem[] = [
  { id: "cli-group-tutorial", label: "Tutorial", quadrant: "tutorial", groupHeader: true },
  { id: "cli-tutorial-install", label: "Install", quadrant: "tutorial" },

  { id: "cli-group-howto", label: "How-to", quadrant: "how-to", groupHeader: true },
  { id: "cli-howto-cities", label: "List cities", quadrant: "how-to" },
  { id: "cli-howto-list", label: "List events from the terminal", quadrant: "how-to" },
  { id: "cli-howto-show", label: "Inspect a single event", quadrant: "how-to" },
  { id: "cli-howto-config", label: "Configure the CLI target", quadrant: "how-to" },

  { id: "cli-group-reference", label: "Reference", quadrant: "reference", groupHeader: true },
  { id: "cli-ref-commands", label: "All commands", quadrant: "reference" },
  ...REFERENCE_COMMAND_SUB_ITEMS,
  { id: "cli-ref-global-flags", label: "Global flags", quadrant: "reference" },
  { id: "cli-ref-exit-codes", label: "Exit codes", quadrant: "reference" },
  { id: "cli-ref-env-vars", label: "Environment variables", quadrant: "reference" },

  { id: "cli-group-explanation", label: "Explanation", quadrant: "explanation", groupHeader: true },
  { id: "cli-explain-readonly", label: "Read-only catalog CLI", quadrant: "explanation" },
];

export function formatExamplesWithLabels(
  examples: readonly { label?: string; command: string }[] | undefined,
): string {
  return (examples ?? [])
    .map((ex) => (ex.label ? `# ${ex.label}\n${ex.command}` : ex.command))
    .join("\n\n");
}

export const CLI_SECTION_ITEMS: NavItem[] = CLI_NAV_ITEMS.filter(isNavSectionLink);

export {
  CITIES_COMMAND,
  CLI_VERSION,
  COMMANDS,
  commandById,
  commandsSupportingJson,
  ENV_VARS,
  EVENTS_LIST_COMMAND,
  EVENTS_SHOW_COMMAND,
  EXIT_CODES,
  GLOBAL_FLAGS,
};

export type { Command };

export const CLI_HOWTO_RECIPES: HowToRecipe[] = [
  {
    id: "cli-howto-cities",
    title: "How to list cities",
    goal: "Inspect every city in the catalog along with its upcoming event count and feed URLs.",
    code: formatExamplesWithLabels(CITIES_COMMAND.examples),
    verify: "Pass `--json` for structured data or `--quiet` to emit one city slug per line.",
  },
  {
    id: "cli-howto-list",
    title: "How to list events from the terminal",
    goal: "Fetch upcoming events filtered by city, kind, free entry, or ISO date bounds.",
    code: formatExamplesWithLabels(EVENTS_LIST_COMMAND.examples),
    verify: "Pass `--limit` up to 1000 and `--offset` to walk the full city catalog. Use `--json` to pipe into `jq`.",
  },
  {
    id: "cli-howto-show",
    title: "How to inspect a single event",
    goal: "Read full descriptions, schedules, venue links, and performers for one event.",
    code: formatExamplesWithLabels(EVENTS_SHOW_COMMAND.examples),
    verify: "Grab a `poster_id` from `localpulse events list --quiet` and pass it to `events show`.",
  },
  {
    id: "cli-howto-config",
    title: "How to configure the CLI target",
    goal: "Point the CLI at a local server or reset back to `https://localpulse.nl`.",
    code: `# Inspect the current target
localpulse config

# Point at local dev
localpulse config set api-url http://localhost:8000

# Reset to production
localpulse config reset`,
    verify: "Config is stored at `~/.config/localpulse/config.json`. `LP_API_URL` overrides it for a single invocation.",
  },
];

export const CLI_EXPLAIN_READONLY = [
  "The public `localpulse` CLI is a strictly read-only client for the Local Pulse event catalog. No login, API key, or token setup is required.",
  "Commands map cleanly to the catalog structure: `cities` lists all cities and feed links, `events list` queries upcoming events with explicit filters and pagination, `events show` inspects one event, and `config` manages the API base URL.",
  "Every command supports `--json` for scripting and agent workflows, and `--help` documents every flag inline.",
] as const;

export const CLI_COMMAND_SAMPLE_OUTPUTS: Partial<Record<string, string>> = {
  cities: `CITY        COUNTRY       VENUES  UPCOMING  JSON
Amsterdam   Netherlands   120     1286      /amsterdam.json
Utrecht     Netherlands   55      729       /utrecht.json
Rotterdam   Netherlands   29      311       /rotterdam.json`,
  "events.list": `Masters of Comedy
  Comedy Cafe, Amsterdam | 2026-12-26 21:00
  https://localpulse.nl/events/amsterdam/e/masters-of-comedy--7b9c2f10

Hang Youth: Hardkoor Nachtmis
  Paradiso, Amsterdam | 2026-12-26 22:00
  https://localpulse.nl/events/amsterdam/e/hang-youth--8c1d3e20`,
  "events.show": `Masters of Comedy
Venue:  Comedy Cafe, Amsterdam
Date:   2026-12-26 21:00
Price:  EUR 23.50
URL:    https://localpulse.nl/events/amsterdam/e/masters-of-comedy--7b9c2f10`,
  config: `API URL: https://localpulse.nl
Stored at: ~/.config/localpulse/config.json`,
  "config.set": `API URL set: https://localpulse.nl
Stored at: ~/.config/localpulse/config.json`,
  "config.reset": `Config reset to defaults.
Removed: ~/.config/localpulse/config.json`,
};

export function buildAgentReference(serverUrl: string): string {
  const toolLines = TOOL_DOCS.map(
    (t) =>
      `${t.name}\n  ${t.purpose}\n  Args: ${t.arguments.join(", ") || "none"}\n  ${t.notes.join(". ")}`,
  ).join("\n\n");

  const mcpBlock = `Local Pulse Developer Reference

MCP Endpoint: ${serverUrl}
Transport: JSON-RPC over Streamable HTTP
Auth: Public read-only (no token needed)

Tools:
${toolLines}
`;

  return `${mcpBlock}\n${buildCliAgentReference()}`;
}
