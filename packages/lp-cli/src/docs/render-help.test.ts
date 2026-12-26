import { describe, expect, test } from "bun:test";

import { commandById } from "./commands";
import { HELP_TEXTS } from "./help-texts";
import { renderHelp, renderHelpById } from "./render-help";
import {
  citiesHelp,
  configHelp,
  eventsHelp,
  eventsListHelp,
  rootHelp,
  showHelp,
} from "../help";

describe("render-help snapshots", () => {
  const cases: Array<[string, () => string]> = [
    ["root", () => rootHelp()],
    ["cities", () => citiesHelp()],
    ["events", () => eventsHelp()],
    ["events.list", () => eventsListHelp()],
    ["events.show", () => showHelp()],
    ["config", () => configHelp()],
  ];

  for (const [id, fn] of cases) {
    test(`help.ts#${id} === HELP_TEXTS[${id}]`, () => {
      expect(fn()).toBe(HELP_TEXTS[id]!);
    });
    test(`renderHelpById(${id}) === HELP_TEXTS[${id}]`, () => {
      expect(renderHelpById(id)).toBe(HELP_TEXTS[id]!);
    });
  }

  test("renderHelp matches renderHelpById", () => {
    expect(renderHelp(commandById("events.list"))).toBe(
      renderHelpById("events.list"),
    );
  });

  test("config.set / config.reset fall back to config parent help", () => {
    expect(renderHelpById("config.set")).toBe(HELP_TEXTS.config!);
    expect(renderHelpById("config.reset")).toBe(HELP_TEXTS.config!);
  });
});
