import { describe, expect, it } from "bun:test";

import { formatConfig, formatConfigReset, formatConfigUpdated } from "./config";
import { makeStyles } from "./styles";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

describe("config views (monochrome)", () => {
  it("formatConfig prints API URL + path; omits the auth line for prod", () => {
    const out = formatConfig(
      { apiUrl: "https://localpulse.nl", authOptional: false, configPath: "/c.json" },
      STYLES_OFF,
    );
    expect(out).toContain("API URL: https://localpulse.nl");
    expect(out).toContain("Config:  /c.json");
    expect(out).not.toContain("Auth:");
  });

  it("formatConfig prints the auth-not-required line for local dev", () => {
    const out = formatConfig(
      { apiUrl: "http://localhost:8080", authOptional: true, configPath: "/c.json" },
      STYLES_OFF,
    );
    expect(out).toContain("Auth:    not required (local server)");
  });

  it("formatConfigUpdated reports new URL + path", () => {
    const out = formatConfigUpdated("http://localhost:8080", "/c.json", STYLES_OFF);
    expect(out).toContain("API URL set to http://localhost:8080");
    expect(out).toContain("/c.json");
  });

  it("formatConfigReset switches between deleted / already-default messages", () => {
    expect(formatConfigReset(true, STYLES_OFF)).toContain("reset to defaults");
    expect(formatConfigReset(false, STYLES_OFF)).toContain("already using defaults");
  });
});

describe("config views (color tripwires)", () => {
  it("emits ANSI when styles enabled", () => {
    expect(
      formatConfig(
        { apiUrl: "x", authOptional: true, configPath: "/c.json" },
        STYLES_ON,
      ),
    ).toContain("\x1b[");
    expect(formatConfigUpdated("x", "/c.json", STYLES_ON)).toContain("\x1b[");
    expect(formatConfigReset(true, STYLES_ON)).toContain("\x1b[");
  });
});
