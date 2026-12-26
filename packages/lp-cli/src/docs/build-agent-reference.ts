import {
  CITIES_COMMAND,
  CONFIG_PARENT_COMMAND,
  EVENTS_LIST_COMMAND,
  EVENTS_SHOW_COMMAND,
} from "./commands";
import { EXIT_CODES } from "./flags";
import { CLI_VERSION } from "./version";

import type { Command } from "./types";

/**
 * Agent-readable reference for the read-only CLI. Rendered from `COMMANDS`
 * metadata so `/dev` devdocs and the "Copy Reference" payload stay in sync.
 */
export function buildAgentReference(): string {
  return [
    `CLI: localpulse (v${CLI_VERSION}, read-only, no auth required)`,
    "",
    "  Cities:",
    `    ${CITIES_COMMAND.usage}`,
    ...flagLines(CITIES_COMMAND),
    "",
    "  Events:",
    `    ${EVENTS_LIST_COMMAND.usage}`,
    ...flagLines(EVENTS_LIST_COMMAND),
    `    ${EVENTS_SHOW_COMMAND.usage}`,
    ...flagLines(EVENTS_SHOW_COMMAND),
    "",
    "  Config:",
    `    ${CONFIG_PARENT_COMMAND.usage}`,
    "    localpulse config set api-url <url>",
    "    localpulse config reset",
    "",
    "Environment:",
    "  LP_API_URL  Override API base URL (default: https://localpulse.nl)",
    "",
    `Exit codes: ${EXIT_CODES.map((e) => `${e.code}=${shortExitMeaning(e.meaning)}`).join(", ")}`,
    "All commands accept `--json` for structured output. `--quiet` (`-q`) outputs one bare value per line for piping.",
  ].join("\n");
}

function flagLines(cmd: Command): string[] {
  return (cmd.flags ?? [])
    .filter((f) => f.name !== "--help")
    .map((f) => `    ${f.name}${f.value ? ` ${f.value}` : ""}  ${f.description}`);
}

function shortExitMeaning(meaning: string): string {
  const cut = meaning.search(/[—;]/);
  return (cut === -1 ? meaning : meaning.slice(0, cut)).trim();
}
