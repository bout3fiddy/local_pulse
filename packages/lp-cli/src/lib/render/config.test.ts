import { describe, expect, it } from "bun:test";

import { formatConfig, formatConfigReset, formatConfigUpdated } from "./config";
import { MONOCHROME } from "./styles";

describe("config views (monochrome)", () => {
  it("formatConfig prints API URL and Config path", () => {
    const out = formatConfig(
      { apiUrl: "https://localpulse.nl", configPath: "/c.json" },
      MONOCHROME,
    );
    expect(out).toContain("API URL: https://localpulse.nl");
    expect(out).toContain("Config:  /c.json");
  });

  it("formatConfigUpdated prints saved confirmation", () => {
    const out = formatConfigUpdated("http://localhost:8000", "/c.json", MONOCHROME);
    expect(out).toContain("API URL set to http://localhost:8000");
    expect(out).toContain("/c.json");
  });

  it("formatConfigReset handles deleted and absent states", () => {
    expect(formatConfigReset(true, MONOCHROME)).toContain("reset");
    expect(formatConfigReset(false, MONOCHROME)).toContain("defaults");
  });
});
