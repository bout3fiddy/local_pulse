/**
 * Device-code wire-contract pins. These constants are read by the backend
 * routes, the CLI client, the SPA approval card, the manifest builder, and
 * skill-body generation — drift here breaks autonomous CLI pairing.
 */

import { describe, expect, test } from "bun:test";

import {
  DEVICE_CODE,
  DEVICE_CODE_PATHS,
  DEVICE_TOKEN_ERROR,
  DEVICE_TOKEN_ERROR_VALUES,
  DEVICE_USER_CODE_ALPHABET,
  DeviceApproveRequestSchema,
  DeviceApproveResponseSchema,
  DeviceCodeResponseSchema,
  DeviceTokenErrorBodySchema,
  DeviceTokenRequestSchema,
  DeviceTokenSuccessSchema,
  formatUserCodeForDisplay,
  normalizeUserCode,
} from "../src/auth/device-code";

describe("DEVICE_CODE constants", () => {
  test("RFC 8628 grant-type string matches the spec", () => {
    expect(DEVICE_CODE.RFC8628_GRANT_TYPE).toBe(
      "urn:ietf:params:oauth:grant-type:device_code",
    );
  });

  test("user codes are 8 chars from a no-confusing-pairs alphabet", () => {
    expect(DEVICE_CODE.USER_CODE_LENGTH).toBe(8);
    // Crockford base32 alphabet minus 0/O/1/I.
    expect(DEVICE_USER_CODE_ALPHABET).not.toMatch(/[01OI]/);
    expect(DEVICE_USER_CODE_ALPHABET).toHaveLength(31);
  });

  test("polling defaults are sane (>=5s floor, capped backoff)", () => {
    expect(DEVICE_CODE.POLL_INTERVAL_SECONDS).toBeGreaterThanOrEqual(5);
    expect(DEVICE_CODE.MAX_POLL_BACKOFF_SECONDS).toBeGreaterThanOrEqual(
      DEVICE_CODE.POLL_INTERVAL_SECONDS,
    );
  });

  test("expiry window is 10 minutes (RFC 8628 reasonable default)", () => {
    expect(DEVICE_CODE.EXPIRES_IN_SECONDS).toBe(600);
  });
});

describe("DEVICE_CODE_PATHS", () => {
  test("all three paths sit under /api/auth/device", () => {
    for (const path of Object.values(DEVICE_CODE_PATHS)) {
      expect(path.startsWith("/api/auth/device")).toBe(true);
    }
  });

  test("paths are stable wire constants — accidental rename fails the build", () => {
    expect(DEVICE_CODE_PATHS).toEqual({
      CODE: "/api/auth/device/code",
      TOKEN: "/api/auth/device/token",
      APPROVE: "/api/auth/device/approve",
    });
  });
});

describe("DeviceCodeResponseSchema", () => {
  test("accepts a well-formed response", () => {
    const parsed = DeviceCodeResponseSchema.safeParse({
      device_code: "abc123",
      user_code: "ABCDEFGH",
      verification_uri: "https://localpulse.nl/dev",
      verification_uri_complete: "https://localpulse.nl/dev?user_code=ABCDEFGH",
      expires_in: 600,
      interval: 5,
    });
    expect(parsed.success).toBe(true);
  });

  test("rejects non-URL verification_uri", () => {
    const parsed = DeviceCodeResponseSchema.safeParse({
      device_code: "abc",
      user_code: "ABC",
      verification_uri: "not-a-url",
      verification_uri_complete: "not-a-url",
      expires_in: 600,
      interval: 5,
    });
    expect(parsed.success).toBe(false);
  });

  test("rejects non-positive expires_in / interval", () => {
    const base = {
      device_code: "abc",
      user_code: "ABC",
      verification_uri: "https://x.test/",
      verification_uri_complete: "https://x.test/",
    };
    expect(
      DeviceCodeResponseSchema.safeParse({ ...base, expires_in: 0, interval: 5 })
        .success,
    ).toBe(false);
    expect(
      DeviceCodeResponseSchema.safeParse({ ...base, expires_in: 600, interval: -1 })
        .success,
    ).toBe(false);
  });
});

describe("DeviceTokenRequestSchema", () => {
  test("locks grant_type to the RFC 8628 literal", () => {
    expect(
      DeviceTokenRequestSchema.safeParse({
        grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
        device_code: "x",
      }).success,
    ).toBe(true);
    expect(
      DeviceTokenRequestSchema.safeParse({
        grant_type: "client_credentials",
        device_code: "x",
      }).success,
    ).toBe(false);
  });
});

describe("DeviceTokenErrorBodySchema", () => {
  test("accepts every RFC 8628 error code wrapped in the envelope", () => {
    for (const code of DEVICE_TOKEN_ERROR_VALUES) {
      expect(
        DeviceTokenErrorBodySchema.safeParse({
          detail: `pairing ${code}`,
          code,
        }).success,
      ).toBe(true);
    }
  });

  test("rejects an unknown error code", () => {
    expect(
      DeviceTokenErrorBodySchema.safeParse({
        detail: "pairing failed",
        code: "unauthorized_client",
      }).success,
    ).toBe(false);
  });

  test("requires the envelope `detail` string", () => {
    expect(
      DeviceTokenErrorBodySchema.safeParse({
        code: DEVICE_TOKEN_ERROR.ACCESS_DENIED,
      }).success,
    ).toBe(false);
  });

  test("DEVICE_TOKEN_ERROR map matches the spec strings", () => {
    expect(DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING).toBe("authorization_pending");
    expect(DEVICE_TOKEN_ERROR.SLOW_DOWN).toBe("slow_down");
    expect(DEVICE_TOKEN_ERROR.ACCESS_DENIED).toBe("access_denied");
    expect(DEVICE_TOKEN_ERROR.EXPIRED_TOKEN).toBe("expired_token");
  });
});

describe("DeviceTokenSuccessSchema", () => {
  test("requires a bearer token_type and a non-empty access_token", () => {
    expect(
      DeviceTokenSuccessSchema.safeParse({
        access_token: "lp_cli_uuid_secret",
        token_type: "bearer",
      }).success,
    ).toBe(true);
    expect(
      DeviceTokenSuccessSchema.safeParse({
        access_token: "",
        token_type: "bearer",
      }).success,
    ).toBe(false);
    expect(
      DeviceTokenSuccessSchema.safeParse({
        access_token: "lp_cli_x",
        token_type: "mac",
      }).success,
    ).toBe(false);
  });
});

describe("DeviceApprove schemas", () => {
  test("DeviceApproveRequestSchema requires a non-empty user_code", () => {
    expect(DeviceApproveRequestSchema.safeParse({ user_code: "" }).success).toBe(
      false,
    );
    expect(
      DeviceApproveRequestSchema.safeParse({ user_code: "ABCDEFGH" }).success,
    ).toBe(true);
  });

  test("DeviceApproveResponseSchema mirrors the request user_code", () => {
    expect(
      DeviceApproveResponseSchema.safeParse({ ok: true, user_code: "ABCDEFGH" })
        .success,
    ).toBe(true);
  });
});

describe("user-code formatters", () => {
  test("formatUserCodeForDisplay splits 8-char codes with a dash", () => {
    expect(formatUserCodeForDisplay("ABCDEFGH")).toBe("ABCD-EFGH");
    expect(formatUserCodeForDisplay("abcdefgh")).toBe("ABCD-EFGH");
  });

  test("formatUserCodeForDisplay leaves wrong-length codes alone (just upper-cases)", () => {
    expect(formatUserCodeForDisplay("ABC")).toBe("ABC");
  });

  test("normalizeUserCode is the inverse of display formatting", () => {
    expect(normalizeUserCode("ABCD-EFGH")).toBe("ABCDEFGH");
    expect(normalizeUserCode("abcd efgh")).toBe("ABCDEFGH");
    expect(normalizeUserCode("AB-CD EFGH")).toBe("ABCDEFGH");
  });
});
