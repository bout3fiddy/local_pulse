import { describe, expect, test } from "bun:test";

import {
  CITIES_COMMAND,
  CLI_COMMANDS,
  COMMANDS,
  CONFIG_PARENT_COMMAND,
  EVENTS_LIST_COMMAND,
  EVENTS_PARENT_COMMAND,
  EVENTS_SHOW_COMMAND,
  TOP_LEVEL_COMMANDS,
  commandById,
  commandsSupportingJson,
  maybeCommandById,
} from "./commands";
import { EXIT_CODES, GLOBAL_FLAGS } from "./flags";
import { CLI_HELP_TEXTS, HELP_TEXTS } from "./help-texts";
import type { Command } from "./types";

const GLOBAL_FLAG_NAMES = new Set(GLOBAL_FLAGS.map((f) => f.name));

const helpTextFor = (cmd: Command): string =>
  HELP_TEXTS[cmd.id] ?? (cmd.parentId ? HELP_TEXTS[cmd.parentId] ?? "" : "");

describe("COMMANDS registry", () => {
  test("exports CLI_COMMANDS and CLI_HELP_TEXTS aliases", () => {
    expect(CLI_COMMANDS).toBe(COMMANDS);
    expect(CLI_HELP_TEXTS).toBe(HELP_TEXTS);
  });

  test("every command has non-empty id, label, summary, usage, helpText", () => {
    for (const cmd of COMMANDS) {
      expect(cmd.id.length).toBeGreaterThan(0);
      expect(cmd.label.length).toBeGreaterThan(0);
      expect(cmd.summary.length).toBeGreaterThan(0);
      expect(cmd.usage.length).toBeGreaterThan(0);
      expect(helpTextFor(cmd).length).toBeGreaterThan(0);
    }
  });

  test("ids are unique and parent/subcommand links resolve", () => {
    const ids = COMMANDS.map((c) => c.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const cmd of COMMANDS) {
      if (cmd.parentId) expect(maybeCommandById(cmd.parentId)).toBeDefined();
      for (const childId of cmd.subcommands ?? []) {
        expect(maybeCommandById(childId)).toBeDefined();
      }
    }
  });

  test("TOP_LEVEL_COMMANDS contains cities, events, config", () => {
    expect(TOP_LEVEL_COMMANDS.map((c) => c.id)).toEqual([
      "cities",
      "events",
      "config",
    ]);
  });

  test("no auth, drafts, publish, edit, or search commands exist", () => {
    for (const removed of ["auth", "drafts", "events.publish", "events.edit", "events.search"]) {
      expect(maybeCommandById(removed)).toBeUndefined();
    }
  });

  test("EVENTS_PARENT_COMMAND.subcommands covers list and show", () => {
    expect(EVENTS_PARENT_COMMAND.subcommands).toEqual([
      "events.list",
      "events.show",
    ]);
    expect(CITIES_COMMAND.id).toBe("cities");
    expect(EVENTS_LIST_COMMAND.id).toBe("events.list");
    expect(EVENTS_SHOW_COMMAND.id).toBe("events.show");
    expect(CONFIG_PARENT_COMMAND.subcommands).toEqual([
      "config.set",
      "config.reset",
    ]);
  });
});

describe("flag drift guards", () => {
  test("every structured flag appears in helpText and vice versa", () => {
    const skipInheritedHelp = new Set(["config.set", "config.reset"]);
    const allKnownFlags = new Set<string>();
    for (const cmd of COMMANDS) {
      for (const flag of cmd.flags ?? []) allKnownFlags.add(flag.name);
    }
    for (const flag of GLOBAL_FLAGS) allKnownFlags.add(flag.name);

    for (const cmd of COMMANDS) {
      for (const flag of cmd.flags ?? []) {
        expect(helpTextFor(cmd)).toContain(flag.name);
      }
      if (skipInheritedHelp.has(cmd.id)) continue;
      const flagsDeclared = new Set((cmd.flags ?? []).map((f) => f.name));
      for (const token of extractFlagTokens(helpTextFor(cmd))) {
        if (GLOBAL_FLAG_NAMES.has(token) || flagsDeclared.has(token)) continue;
        if ((cmd.id === "root" || cmd.subcommands) && allKnownFlags.has(token)) continue;
        throw new Error(`Command '${cmd.id}' helpText mentions undeclared flag '${token}'`);
      }
    }
  });
});

describe("exit codes and JSON coverage", () => {
  test("EXIT_CODES cover read-only CLI exits (0, 1, 3, 6)", () => {
    expect(EXIT_CODES.map((e) => e.code)).toEqual(["0", "1", "3", "6"]);
  });

  test("commandsSupportingJson includes cities, events.list, events.show, config", () => {
    const ids = new Set(commandsSupportingJson().map((c) => c.id));
    expect(ids.has("cities")).toBe(true);
    expect(ids.has("events.list")).toBe(true);
    expect(ids.has("events.show")).toBe(true);
    expect(ids.has("config")).toBe(true);
  });

  test("commandById throws for unknown id", () => {
    expect(() => commandById("nonexistent")).toThrow();
  });
});

function extractFlagTokens(text: string): Set<string> {
  const out = new Set<string>();
  const re = /(?<![/\w])--[a-z][a-z0-9-]*/g;
  for (const match of text.matchAll(re)) out.add(match[0]);
  return out;
}
