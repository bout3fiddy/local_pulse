import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerSecurityTxtRoute } from "../../../../src/routes/seo/well-known/security-txt";

function setEnv(overrides: Record<string, string | undefined>): void {
  for (const [k, v] of Object.entries(overrides)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetSettingsForTesting();
}

beforeEach(() => {
  setEnv({
    ENVIRONMENT: "test",
    LOCAL_MODE: "true",
    APP_NAME: "Local Pulse",
    OBSERVABILITY_PROVIDER: "noop",
    SITE_URL: "https://localpulse.nl",
  });
});

afterEach(() => {
  setEnv({
    ENVIRONMENT: undefined,
    LOCAL_MODE: undefined,
    APP_NAME: undefined,
    OBSERVABILITY_PROVIDER: undefined,
    SITE_URL: undefined,
  });
});

describe("GET /.well-known/security.txt", () => {
  test("serves RFC 9116 security.txt with Contact, Expires, and Canonical", async () => {
    const app = new Hono<AppEnv>();
    registerSecurityTxtRoute(app);
    const res = await app.request("/.well-known/security.txt");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("text/plain");
    const body = await res.text();
    expect(body).toContain("Contact: mailto:fiddyresearch@gmail.com");
    expect(body).toContain("Expires: 2027-12-29T00:00:00.000Z");
    expect(body).toContain("Canonical: https://localpulse.nl/.well-known/security.txt");
    expect(body).toContain("Preferred-Languages: en, nl");
  });
});
