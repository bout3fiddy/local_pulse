import {
  CITIES_COMMAND,
  CONFIG_PARENT_COMMAND,
  CONFIG_RESET_COMMAND,
  CONFIG_SET_COMMAND,
  EVENTS_LIST_COMMAND,
  EVENTS_PARENT_COMMAND,
  EVENTS_SHOW_COMMAND,
} from "../../docs/commands";
import type { Command, Flag } from "../../docs/types";
import { assertNoUnknownFlags, type ParsedArgv } from "./argv";

export type CommandKey =
  | "cities"
  | "events"
  | "events/list"
  | "events/show"
  | "config"
  | "config/set"
  | "config/reset";

const UNIVERSAL_FLAGS: ReadonlySet<string> = new Set(["help", "json", "quiet"]);

function flagNamesFor(cmd: Command): ReadonlySet<string> {
  const set = new Set<string>(UNIVERSAL_FLAGS);
  for (const flag of (cmd.flags ?? []) as readonly Flag[]) {
    set.add(flag.name.replace(/^--/, ""));
  }
  return set;
}

export const KNOWN_FLAGS: ReadonlyMap<CommandKey, ReadonlySet<string>> = new Map([
  ["cities", flagNamesFor(CITIES_COMMAND)],
  ["events", flagNamesFor(EVENTS_PARENT_COMMAND)],
  ["events/list", flagNamesFor(EVENTS_LIST_COMMAND)],
  ["events/show", flagNamesFor(EVENTS_SHOW_COMMAND)],
  ["config", flagNamesFor(CONFIG_PARENT_COMMAND)],
  ["config/set", flagNamesFor(CONFIG_SET_COMMAND)],
  ["config/reset", flagNamesFor(CONFIG_RESET_COMMAND)],
]);

export function knownFlagsFor(commandKey: CommandKey): ReadonlySet<string> {
  return KNOWN_FLAGS.get(commandKey)!;
}

export function validateFlags(
  parsed: ParsedArgv,
  commandKey: CommandKey,
  humanLabel: string,
): void {
  assertNoUnknownFlags(parsed, humanLabel, knownFlagsFor(commandKey));
}
