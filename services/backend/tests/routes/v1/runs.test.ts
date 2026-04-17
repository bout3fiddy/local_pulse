/**
 * `GET /api/v1/runs/:run_id/status` — legacy enrichment-status mapping.
 *
 * The CLI binary still parses `enriched` + `pending_enrichment` strings to
 * decide readiness / processing state — these tests assert both survive
 * the Python → TypeScript port.
 */

import {
  afterAll,
  afterEach,
  beforeAll,
  describe,
  expect,
  test,
} from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../../src/app/createApp";
import { resetSettingsForTesting } from "../../../src/config/env";
import {
  buildRunStatusResponse,
  LEGACY_RUN_STATUS_PROCESSING,
  LEGACY_RUN_STATUS_READY,
} from "../../../src/services/cli/runs";

const ORIGINAL_ENV = { ...process.env };
const TEST_RUN_ID = "11111111-2222-3333-4444-555555555555";

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.SITE_URL = "https://localpulse.nl";
  process.env.APP_NAME = "Local Pulse";
  process.env.AUTH_BYPASS = "true";
  process.env.AUTH_BYPASS_IN_TESTS = "true";
  process.env.AUTH_BYPASS_USER_EMAIL = "owner@example.com";
  process.env.AUTH_BYPASS_USER_ID = "00000000-0000-0000-0000-000000000001";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

afterEach(() => {
  resetSettingsForTesting();
  process.env.SITE_URL = "https://localpulse.nl";
});

describe("buildRunStatusResponse()", () => {
  const baseRow = {
    poster_id: TEST_RUN_ID,
    status: "uploading",
    uploaded_by: "owner@example.com",
    failed_reason: null,
    published: true,
    title: "Jazz Night",
    is_safe: null,
    rejection_reason: null,
  } as const;

  test("preserves the legacy `enriched` ready state", () => {
    const out = buildRunStatusResponse(
      { ...baseRow, status: LEGACY_RUN_STATUS_READY },
      TEST_RUN_ID,
    );
    expect(out.status).toBe("enriched");
    expect(out.is_ready).toBe(true);
    expect(out.terminal).toBe(true);
    expect(out.event_url).toBe(`https://localpulse.nl/event/${TEST_RUN_ID}/`);
  });

  test("preserves the legacy `pending_enrichment` processing flag", () => {
    const out = buildRunStatusResponse(
      { ...baseRow, status: LEGACY_RUN_STATUS_PROCESSING },
      TEST_RUN_ID,
    );
    expect(out.status).toBe("pending_enrichment");
    expect(out.is_processing).toBe(true);
    expect(out.is_ready).toBe(false);
    expect(out.terminal).toBe(false);
    expect(out.event_url).toBeNull();
  });

  test("treats `compiled` as ready (post Phase-4 happy path)", () => {
    const out = buildRunStatusResponse(
      { ...baseRow, status: "compiled" },
      TEST_RUN_ID,
    );
    expect(out.is_ready).toBe(true);
    expect(out.terminal).toBe(true);
    expect(out.event_url).toBe(`https://localpulse.nl/event/${TEST_RUN_ID}/`);
  });

  test("maps unsafe rows with rejection reason and clears event_url", () => {
    const out = buildRunStatusResponse(
      {
        ...baseRow,
        status: "compiled",
        is_safe: false,
        rejection_reason: "nsfw_content",
      },
      TEST_RUN_ID,
    );
    expect(out.is_ready).toBe(true);
    expect(out.is_rejected).toBe(true);
    expect(out.rejection_reason).toBe("nsfw_content");
    expect(out.terminal).toBe(true);
  });

  test("maps failed state with failed_reason", () => {
    const out = buildRunStatusResponse(
      {
        ...baseRow,
        status: "failed",
        failed_reason: "vision_timeout",
        published: null,
      },
      TEST_RUN_ID,
    );
    expect(out.is_failed).toBe(true);
    expect(out.failed_reason).toBe("vision_timeout");
    // Python treats `published is None` as True (back-compat default).
    expect(out.published).toBe(true);
    expect(out.terminal).toBe(true);
    expect(out.event_url).toBeNull();
  });
});

describe("route wiring", () => {
  test("returns 422 for non-UUID run_id", async () => {
    process.env.AUTH_BYPASS = "true";
    process.env.AUTH_BYPASS_USER_EMAIL = "owner@example.com";
    process.env.AUTH_BYPASS_USER_ID = "00000000-0000-0000-0000-000000000001";
    resetSettingsForTesting();
    const { registerRunStatusRoute } = await import(
      "../../../src/routes/v1/runs"
    );
    const app = new Hono<AppEnv>();
    registerRunStatusRoute(app);
    const res = await app.request("/api/v1/runs/not-a-uuid/status");
    expect(res.status).toBe(422);
  });
});
