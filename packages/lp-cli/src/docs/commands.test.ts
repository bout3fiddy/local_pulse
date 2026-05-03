import { describe, expect, test } from "bun:test";

import { CHARTER_SECTIONS, extractCharterSectionFrom } from "@localpulse/api-contracts/docs";
import { CHARTER_MD } from "@localpulse/api-contracts/docs/charter-text";
import {
  AUTH_LOGIN_COMMAND,
  AUTH_PARENT_COMMAND,
  COMMANDS,
  commandById,
  commandsSupportingJson,
  CONFIG_PARENT_COMMAND,
  DRAFTS_CREATE_COMMAND,
  DRAFTS_PARENT_COMMAND,
  EVENTS_PARENT_COMMAND,
  EVENTS_PUBLISH_COMMAND,
  maybeCommandById,
  TOP_LEVEL_COMMANDS,
} from "./commands";
import { EXIT_CODES, GLOBAL_FLAGS } from "./flags";
import { HELP_TEXTS } from "./help-texts";

import type { Command } from "./types";

const GLOBAL_FLAG_NAMES = new Set(GLOBAL_FLAGS.map((f) => f.name));

// Help text for a command, falling through to its parent (auth.status/logout,
// config.set/reset inherit from auth/config).
const helpTextFor = (cmd: Command): string =>
  HELP_TEXTS[cmd.id] ?? (cmd.parentId ? HELP_TEXTS[cmd.parentId] ?? "" : "");

describe("COMMANDS registry", () => {
  test("every command has a non-empty id, label, summary, usage, helpText", () => {
    for (const cmd of COMMANDS) {
      expect(cmd.id.length).toBeGreaterThan(0);
      expect(cmd.label.length).toBeGreaterThan(0);
      expect(cmd.summary.length).toBeGreaterThan(0);
      expect(cmd.usage.length).toBeGreaterThan(0);
      expect(helpTextFor(cmd).length).toBeGreaterThan(0);
    }
  });

  test("ids are unique", () => {
    const ids = COMMANDS.map((c) => c.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  test("every parentId resolves to an existing command", () => {
    for (const cmd of COMMANDS) {
      if (!cmd.parentId) continue;
      expect(maybeCommandById(cmd.parentId)).toBeDefined();
    }
  });

  test("every subcommand id in subcommands[] resolves", () => {
    for (const cmd of COMMANDS) {
      for (const childId of cmd.subcommands ?? []) {
        expect(maybeCommandById(childId)).toBeDefined();
      }
    }
  });

  test("TOP_LEVEL_COMMANDS contains every non-subcommand except root", () => {
    const tops = COMMANDS.filter((c) => !c.parentId && c.id !== "root");
    expect(new Set(TOP_LEVEL_COMMANDS.map((c) => c.id))).toEqual(
      new Set(tops.map((c) => c.id)),
    );
  });

  test("commandById throws for unknown id", () => {
    expect(() => commandById("nonexistent")).toThrow();
  });

  test("legacy root verbs (publish/search/edit) are not registered as top-level ids", () => {
    expect(maybeCommandById("publish")).toBeUndefined();
    expect(maybeCommandById("search")).toBeUndefined();
    expect(maybeCommandById("edit")).toBeUndefined();
  });
});

describe("flag drift guards", () => {
  test("every structured flag appears as a token in the command's helpText", () => {
    for (const cmd of COMMANDS) {
      for (const flag of cmd.flags ?? []) {
        expect(helpTextFor(cmd)).toContain(flag.name);
      }
    }
  });

  test("every --flag token in helpText is declared in flags[] or is a global flag", () => {
    // Commands whose helpText is inherited from a parent (auth.status, auth.logout,
    // config.set, config.reset) declare only the flags that actually apply to
    // them; the parent help text lists more. Skip those in this direction.
    const skipInheritedHelp = new Set(["auth.status", "auth.logout", "config.set", "config.reset"]);
    // Root help lists flags across every subcommand in its quickstart block.
    const allKnownFlags = new Set<string>();
    for (const cmd of COMMANDS) {
      for (const flag of cmd.flags ?? []) allKnownFlags.add(flag.name);
    }
    for (const flag of GLOBAL_FLAGS) allKnownFlags.add(flag.name);

    for (const cmd of COMMANDS) {
      if (skipInheritedHelp.has(cmd.id)) continue;
      const flagsDeclared = new Set((cmd.flags ?? []).map((f) => f.name));
      const tokens = extractFlagTokens(helpTextFor(cmd));
      for (const token of tokens) {
        if (GLOBAL_FLAG_NAMES.has(token)) continue;
        if (flagsDeclared.has(token)) continue;
        // Root help and parent dispatchers (drafts, auth, config) legitimately
        // mention flags from their subcommands.
        if (cmd.id === "root" || cmd.subcommands) {
          if (allKnownFlags.has(token)) continue;
        }
        throw new Error(
          `Command '${cmd.id}' helpText mentions flag '${token}' but it is not declared in flags[] or GLOBAL_FLAGS. Add it to commands.ts.`,
        );
      }
    }
  });
});

describe("onboarding order", () => {
  test("ROOT_COMMAND helpText lists commands in onboarding order", () => {
    const rootHelp = helpTextFor(commandById("root"));
    const lines = rootHelp.split("\n");
    const commandsBlockStart = lines.findIndex((l) => l.startsWith("Commands:"));
    expect(commandsBlockStart).toBeGreaterThan(-1);
    const commandLines = lines.slice(commandsBlockStart + 1, commandsBlockStart + 14);
    const firstWord = commandLines
      .map((l) => l.trim().split(/\s+/)[0])
      .filter((w) => w && w.length > 0);
    // Onboarding order: auth → drafts list/create/edit/schema/lint/delete/publish → events publish/search/show/edit → config
    expect(firstWord).toEqual([
      "auth",
      "drafts",
      "drafts",
      "drafts",
      "drafts",
      "drafts",
      "drafts",
      "drafts",
      "events",
      "events",
      "events",
      "events",
      "config",
    ]);
  });
});

describe("exit codes", () => {
  test("EXIT_CODES cover the categories produced by lib/emit.ts#classifyError and in-command emitError sites", () => {
    // 0 = success (printed by commands themselves, not emit.ts)
    // 1 = general/validation/usage
    // 2 = auth_failed (401/403 or "token" in message)
    // 3 = api_error 5xx
    // 4 = pairing_required (non-TTY, no credentials) — set by
    //     ensureAuthenticatedToken before any command runs.
    // 5 = duplicate_event (publish 409)
    // 6 = draft_not_found (drafts edit|delete 404)
    const codes = EXIT_CODES.map((e) => e.code).sort();
    expect(codes).toEqual(["0", "1", "2", "3", "4", "5", "6"]);
  });
});

describe("charter sections", () => {
  test("CHARTER_SECTIONS count matches ## heading count in draft-quality.md", () => {
    // Independent parse: ask for every known section by name and confirm each
    // exists in the raw markdown.
    const known = [
      "architecture",
      "venue",
      "specificity",
      "paragraphs",
      "description",
      "mining",
      "voice",
      "entities",
      "embeds",
      "performers",
      "lineup",
      "tags",
      "pricing",
      "translation",
      "integrity",
      "poster-media",
      "workflow",
    ];
    for (const name of known) {
      expect(extractCharterSectionFrom(CHARTER_MD, name)).toBeTruthy();
    }
    expect(CHARTER_SECTIONS.length).toBe(known.length);
  });

  test("CHARTER_MD contains a heading for every CHARTER_SECTIONS entry", () => {
    // Drift guard for the charter markdown ↔ section-id index. The
    // charter sections are the source of truth for `charter_anchor`
    // values emitted by audit findings — every anchor must resolve to a
    // real heading in `draft-quality.md`.
    for (const section of CHARTER_SECTIONS) {
      expect(extractCharterSectionFrom(CHARTER_MD, section.id)).toBeTruthy();
    }
  });
});

describe("JSON output coverage", () => {
  test("every command that supports --json is discoverable via commandsSupportingJson()", () => {
    const ids = new Set(commandsSupportingJson().map((c) => c.id));
    // Every command we ship today advertises --json in its flags (except the
    // pure parent dispatchers `drafts` / `events` / `auth`, which list --json
    // via their subcommands, and ROOT which lists it as a global).
    expect(ids.has("events.publish")).toBe(true);
    expect(ids.has("events.search")).toBe(true);
    expect(ids.has("events.show")).toBe(true);
    expect(ids.has("events.edit")).toBe(true);
    expect(ids.has("drafts.list")).toBe(true);
    expect(ids.has("drafts.create")).toBe(true);
    expect(ids.has("drafts.edit")).toBe(true);
    expect(ids.has("drafts.lint")).toBe(true);
    expect(ids.has("drafts.delete")).toBe(true);
    expect(ids.has("drafts.publish")).toBe(true);
    expect(ids.has("auth.login")).toBe(true);
    expect(ids.has("auth.status")).toBe(true);
    expect(ids.has("auth.logout")).toBe(true);
    expect(ids.has("config")).toBe(true);
  });
});

describe("key command shape", () => {
  test("EVENTS_PUBLISH_COMMAND declares audit-blocking and schema+audit refs", () => {
    expect(EVENTS_PUBLISH_COMMAND.auditBlocks).toBe(true);
    expect(EVENTS_PUBLISH_COMMAND.schemaRef).toBe(true);
    expect(EVENTS_PUBLISH_COMMAND.auditRef).toBe(true);
    expect(EVENTS_PUBLISH_COMMAND.charterRef).toBe(true);
  });

  // Every audit-running surface blocks on any finding (no warn-only
  // tier). The frontend devdocs page renders the same `auditBlocks`
  // metadata, so a `false` here would publish a stale "drafts create
  // warns" claim to /dev.
  test("DRAFTS_CREATE_COMMAND blocks on audit findings (parity with publish)", () => {
    expect(DRAFTS_CREATE_COMMAND.auditBlocks).toBe(true);
  });

  test("EVENTS_PARENT_COMMAND.subcommands covers publish/search/show/edit", () => {
    expect(EVENTS_PARENT_COMMAND.subcommands).toEqual([
      "events.publish",
      "events.search",
      "events.show",
      "events.edit",
    ]);
  });

  test("DRAFTS_PARENT_COMMAND.subcommands covers list/create/edit/schema/lint/delete/publish", () => {
    expect(DRAFTS_PARENT_COMMAND.subcommands).toEqual([
      "drafts.list",
      "drafts.create",
      "drafts.edit",
      "drafts.schema",
      "drafts.lint",
      "drafts.delete",
      "drafts.publish",
    ]);
  });

  test("AUTH_PARENT_COMMAND.subcommands covers login/status/logout", () => {
    expect(AUTH_PARENT_COMMAND.subcommands).toEqual([
      "auth.login",
      "auth.status",
      "auth.logout",
    ]);
  });

  test("CONFIG_PARENT_COMMAND.subcommands covers set/reset", () => {
    expect(CONFIG_PARENT_COMMAND.subcommands).toEqual(["config.set", "config.reset"]);
  });

  test("AUTH_LOGIN_COMMAND declares the token-paste, device-flow, api-url, json, and help flags", () => {
    const names = new Set((AUTH_LOGIN_COMMAND.flags ?? []).map((f) => f.name));
    expect(names).toEqual(
      new Set(["--token", "--device", "--api-url", "--json", "--help"]),
    );
  });
});

/** Extract bare `--flag` tokens from prose — excludes flags inside URLs/JSON. */
function extractFlagTokens(text: string): Set<string> {
  const out = new Set<string>();
  // Match --word sequences that start at a word boundary and end before a
  // non-flag character. Stops at spaces, punctuation, angle brackets, quotes,
  // parens, commas.
  const re = /(?<![/\w])--[a-z][a-z0-9-]*/g;
  for (const match of text.matchAll(re)) {
    out.add(match[0]);
  }
  return out;
}
