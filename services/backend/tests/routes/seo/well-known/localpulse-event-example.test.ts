/**
 * Event example endpoint — `/.well-known/localpulse/event-example.json`.
 *
 * The fixture is the agent's "copy → edit → drafts lint → events
 * publish" starting point, so the test pins three contracts: the
 * served body parses against the **CLI input schema** (what
 * `drafts lint`/`events publish` accept), the wire shape produced by
 * `mapInputToWire` parses against `EventDraftDataSchema`, and the
 * editorial audit on that wire shape produces zero findings. If any
 * fail, the agent bootstrap path described in the publish skill body
 * breaks.
 */

import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { Hono } from "hono";

import {
  EventDraftDataSchema,
  type EventDraftData,
} from "@localpulse/api-contracts";
import { buildEventExample } from "@localpulse/api-contracts/docs";
import { auditEventDraftData } from "../../../../../../packages/lp-cli/src/lib/audit";
import { validateEventInput } from "../../../../../../packages/lp-cli/src/lib/schema/event-input";
import { mapInputToWire } from "../../../../../../packages/lp-cli/src/lib/wire/event-input-to-wire";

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
  test("the served example parses against the CLI input schema (what `drafts lint` accepts)", async () => {
    // Regression: the example used to emit the flat wire shape
    // (`description: string`, `description_paragraphs: string[]`),
    // which v0.13.0's strict CLI input rejects. The publish skill
    // body still tells agents to copy this body and run
    // `localpulse drafts lint event.json --json` as step 4, so the
    // shape must match `EventInputObjectSchema` or the bootstrap
    // path fails with `schema_invalid`.
    const app = new Hono<AppEnv>();
    registerLocalpulseEventExampleRoute(app);
    const res = await app.request("/.well-known/localpulse/event-example.json");
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/json");
    const body = await res.json();
    const parsed = validateEventInput(body);
    if (!parsed.ok) {
      const summary = parsed.findings
        .map((f) => `${f.field}: ${f.message}`)
        .join("\n  ");
      throw new Error(
        `event-example.json failed CLI input validation:\n  ${summary}`,
      );
    }
  });

  test("the served example, mapped to wire, parses against EventDraftDataSchema and audits clean", async () => {
    const app = new Hono<AppEnv>();
    registerLocalpulseEventExampleRoute(app);
    const res = await app.request("/.well-known/localpulse/event-example.json");
    const body = await res.json();
    const parsed = validateEventInput(body);
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) return;
    const wire = mapInputToWire(parsed.data);
    const wireParsed = EventDraftDataSchema.safeParse(wire);
    expect(wireParsed.success).toBe(true);
    const result = auditEventDraftData(wire);
    if (result.findings.length > 0) {
      const summary = result.findings
        .map((f) => `${f.field}: ${f.message}`)
        .join("\n  ");
      throw new Error(
        `event-example.json (post-map) produced audit findings:\n  ${summary}`,
      );
    }
  });

  test("datetime range is generated relative to `now` — survives a synthetic future clock", () => {
    // The previous fixture hardcoded `2026-09-15`, so `auditCoreFields`
    // would start failing on that date even though no code had
    // changed. Pinning to a relative clock proves the example stays
    // valid at an arbitrary future wall-clock time.
    const farFuture = new Date("2099-03-14T12:00:00Z");
    const example = buildEventExample(farFuture);
    for (const range of example.event_datetime_ranges) {
      expect(new Date(range.start).getTime()).toBeGreaterThan(farFuture.getTime());
      expect(new Date(range.stop).getTime()).toBeGreaterThan(
        new Date(range.start).getTime(),
      );
    }
    const parsed = validateEventInput(example);
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) return;
    const wire: EventDraftData = mapInputToWire(parsed.data);
    expect(EventDraftDataSchema.safeParse(wire).success).toBe(true);
    const audit = auditEventDraftData(wire);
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
