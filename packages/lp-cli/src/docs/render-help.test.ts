import { describe, expect, test } from "bun:test";

import { commandById } from "./commands";
import { HELP_TEXTS } from "./help-texts";
import { renderHelp, renderHelpById } from "./render-help";
import {
  authHelp,
  authLoginHelp,
  configHelp,
  draftsCreateHelp,
  draftsDeleteHelp,
  draftsEditHelp,
  draftsHelp,
  draftsListHelp,
  draftsLintHelp,
  draftsSchemaHelp,
  editHelp,
  eventsHelp,
  publishHelp,
  rootHelp,
  searchHelp,
  showHelp,
} from "../help";

/**
 * Byte-for-byte snapshot tests. `HELP_TEXTS` is the single source — both
 * `help.ts` functions and `renderHelp()` read from it — so these assertions
 * catch any accidental whitespace or wording drift.
 */
describe("render-help snapshots", () => {
  const cases: Array<[string, () => string]> = [
    ["root", () => rootHelp()],
    ["events", () => eventsHelp()],
    ["events.publish", () => publishHelp()],
    ["events.search", () => searchHelp()],
    ["events.show", () => showHelp()],
    ["events.edit", () => editHelp()],
    ["drafts", () => draftsHelp()],
    ["drafts.list", () => draftsListHelp()],
    ["drafts.create", () => draftsCreateHelp()],
    ["drafts.edit", () => draftsEditHelp()],
    ["drafts.schema", () => draftsSchemaHelp()],
    ["drafts.lint", () => draftsLintHelp()],
    ["drafts.delete", () => draftsDeleteHelp()],
    ["auth", () => authHelp()],
    ["auth.login", () => authLoginHelp()],
    ["config", () => configHelp()],
  ];

  for (const [id, fn] of cases) {
    test(`help.ts#${id} === HELP_TEXTS[${id}]`, () => {
      expect(fn()).toBe(HELP_TEXTS[id]!);
    });
    test(`renderHelpById(${id}) === HELP_TEXTS[${id}]`, () => {
      expect(renderHelpById(id)).toBe(HELP_TEXTS[id]!);
    });
    test(`renderHelp(${id}) === help.ts#${id}()`, () => {
      expect(renderHelpById(id)).toBe(fn());
    });
  }

  test("renderHelp returns the same string as renderHelpById for the same id", () => {
    const cmd = commandById("events.publish");
    expect(renderHelp(cmd)).toBe(renderHelpById("events.publish"));
  });

  test("auth.status / auth.logout fall back to the auth parent help", () => {
    expect(renderHelpById("auth.status")).toBe(HELP_TEXTS.auth!);
    expect(renderHelpById("auth.logout")).toBe(HELP_TEXTS.auth!);
  });

  test("config.set / config.reset fall back to the config parent help", () => {
    expect(renderHelpById("config.set")).toBe(HELP_TEXTS.config!);
    expect(renderHelpById("config.reset")).toBe(HELP_TEXTS.config!);
  });
});
