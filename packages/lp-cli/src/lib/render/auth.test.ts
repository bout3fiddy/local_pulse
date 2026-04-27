import { describe, expect, it } from "bun:test";

import {
  formatAuthAnonymousLocal,
  formatAuthDevicePrompt,
  formatAuthLoggedOut,
  formatAuthLoginSuccess,
  formatAuthStatusFailure,
  formatAuthStatusOk,
  formatAuthStatusUnauthenticated,
  formatHumanPairingStatusBlock,
} from "./auth";
import { makeStyles } from "./styles";
import type { FailureEnvelope } from "../emit";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

describe("auth views (monochrome)", () => {
  it("formatAuthLoginSuccess names the credentials path", () => {
    const out = formatAuthLoginSuccess("/path/to/creds.json", STYLES_OFF);
    expect(out).toContain("Authenticated.");
    expect(out).toContain("/path/to/creds.json");
  });

  it("formatAuthDevicePrompt includes the verification URI and a formatted user code", () => {
    const out = formatAuthDevicePrompt(
      {
        user_code: "ABCD-1234",
        verification_uri: "https://localpulse.nl/dev/pair",
        verification_uri_complete: "https://localpulse.nl/dev/pair?code=ABCD-1234",
      },
      STYLES_OFF,
    );
    expect(out).toContain("Authorize this CLI:");
    expect(out).toContain("https://localpulse.nl/dev/pair?code=ABCD-1234");
    expect(out).toContain("Waiting for approval...");
  });

  it("formatAuthStatusOk renders email + API + source", () => {
    const out = formatAuthStatusOk(
      { email: "user@example.com", apiUrl: "https://localpulse.nl", source: "/cred" },
      STYLES_OFF,
    );
    expect(out).toContain("user@example.com");
    expect(out).toContain("https://localpulse.nl");
    expect(out).toContain("/cred");
  });

  it("formatAuthStatusUnauthenticated points at device login", () => {
    const out = formatAuthStatusUnauthenticated("https://localpulse.nl", STYLES_OFF);
    expect(out).toContain("Not authenticated.");
    expect(out).toContain("auth login --device");
  });

  it("formatAuthStatusFailure includes the detail and remediation", () => {
    const out = formatAuthStatusFailure({
      detail: "401 Unauthorized",
      apiUrl: "https://localpulse.nl",
      source: "LP_TOKEN",
      styles: STYLES_OFF,
    });
    expect(out).toContain("401 Unauthorized");
    expect(out).toContain("auth login --device");
  });

  it("formatAuthLoggedOut switches between deleted/no-creds messages", () => {
    expect(formatAuthLoggedOut(true, STYLES_OFF)).toContain("Logged out.");
    expect(formatAuthLoggedOut(false, STYLES_OFF)).toContain("No credentials found.");
  });

  it("formatAuthAnonymousLocal labels the local-server case", () => {
    const out = formatAuthAnonymousLocal("http://localhost:8080", STYLES_OFF);
    expect(out).toContain("Auth not required");
    expect(out).toContain("http://localhost:8080");
  });

  it("formatHumanPairingStatusBlock includes URL and conditional user code", () => {
    const env: FailureEnvelope = {
      status: "failure",
      code: "auth_device_pairing_required",
      message: "pairing pending",
      next_action: { action: "pair_device" },
      exit_code: 4,
      verification_uri_complete: "https://localpulse.nl/dev/pair?code=ABCD",
      user_code: "ABCD-1234",
    };
    const out = formatHumanPairingStatusBlock(env, "https://localpulse.nl", STYLES_OFF);
    expect(out).toContain("https://localpulse.nl/dev/pair?code=ABCD");
    expect(out).toContain("ABCD-1234");
  });
});

describe("auth views (color tripwires)", () => {
  it("emits ANSI when styles enabled", () => {
    expect(formatAuthLoginSuccess("/x", STYLES_ON)).toContain("\x1b[");
    expect(formatAuthStatusUnauthenticated("https://x.test", STYLES_ON)).toContain("\x1b[");
    expect(formatAuthLoggedOut(true, STYLES_ON)).toContain("\x1b[");
  });
});
