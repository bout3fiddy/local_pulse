/**
 * Event example endpoint — `/.well-known/localpulse/event-example.json`.
 *
 * The fixture is the agent's "known-good starting point", so the test
 * pins both contracts: the schema (must parse) and the editorial audit
 * (must produce zero findings). If either ever fails, agents that copy
 * the example will get a confusing CLI error.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import {
  EventDraftDataSchema,
  type EventDraftData,
} from "@localpulse/api-contracts";
import { buildEventExample } from "@localpulse/api-contracts/docs";
import { auditEventDraftData } from "../../../../../../packages/lp-cli/src/lib/event-draft-audit";

import type { AppEnv } from "../../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../../src/config/env";
import { registerLocalpulseEventExampleRoute } from "../../../../src/routes/seo/well-known/localpulse/event-example";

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

describe("GET /.well-known/localpulse/event-example.json", () => {
  test("the served example parses against EventDraftDataSchema", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseEventExampleRoute(app);
    const res = await app.request("/.well-known/localpulse/event-example.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = await res.json();
    const parsed = EventDraftDataSchema.safeParse(body);
    if (!parsed.success) {
      throw new Error(
        `event-example.json failed schema parse: ${JSON.stringify(parsed.error.issues, null, 2)}`,
      );
    }
  });

  test("the served example passes the editorial audit with zero findings", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseEventExampleRoute(app);
    const res = await app.request("/.well-known/localpulse/event-example.json");
    const body = (await res.json()) as EventDraftData;
    const result = auditEventDraftData(body);
    if (result.findings.length > 0) {
      const summary = result.findings
        .map((f) => `${f.field}: ${f.message}`)
        .join("\n  ");
      throw new Error(
        `event-example.json produced audit findings:\n  ${summary}`,
      );
    }
  });

  test("datetime range is generated relative to `now` — survives a synthetic future clock", () => {
    // Regression: the previous fixture hardcoded `2026-09-15`, so
    // `auditCoreFields` would start failing on that date even though no
    // code had changed. Pinning to a relative clock lets us prove the
    // example stays valid at an arbitrary future wall-clock time.
    const farFuture = new Date("2099-03-14T12:00:00Z");
    const example = buildEventExample(farFuture);
    for (const range of example.event_datetime_ranges) {
      expect(new Date(range.start).getTime()).toBeGreaterThan(farFuture.getTime());
      expect(new Date(range.stop).getTime()).toBeGreaterThan(
        new Date(range.start).getTime(),
      );
    }
    const parsed = EventDraftDataSchema.safeParse(example);
    expect(parsed.success).toBe(true);
    const audit = auditEventDraftData(example as EventDraftData);
    if (audit.findings.length > 0) {
      const summary = audit.findings
        .map((f) => `${f.field}: ${f.message}`)
        .join("\n  ");
      throw new Error(
        `buildEventExample(far-future) produced audit findings:\n  ${summary}`,
      );
    }
  });
});
