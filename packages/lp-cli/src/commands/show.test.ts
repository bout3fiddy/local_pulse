import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { parseArgv } from "../lib/runtime";
import type { ResolvedEnv } from "../lib/runtime";
import { captureStdout } from "../lib/test-fixtures";
import { runShow } from "./show";

const LOCAL_ENV: ResolvedEnv = {
  api_url: "http://localhost:8000",
  auth_optional: true,
};

const POSTER_ID = "abc-123";
const EDITABLE_PAYLOAD = {
  poster_id: POSTER_ID,
  event: {
    title: "Test Event",
    description: "A description",
    venue_city: "Amsterdam",
    ticketing_url: "https://tickets.example/buy",
    is_cancelled: false,
    is_sold_out: false,
    is_postponed: false,
    entities: [],
  },
  media: [
    { id: "m1", media_type: "image/jpeg", is_primary: true },
  ],
};

const ORIGINAL_FETCH = globalThis.fetch;

beforeEach(() => {
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    if (url.endsWith(`/api/cli/events/${POSTER_ID}/editable`)) {
      return new Response(JSON.stringify(EDITABLE_PAYLOAD), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    return new Response(JSON.stringify({ detail: { code: "not_found", message: "missing" } }), {
      status: 404,
      headers: { "content-type": "application/json" },
    });
  }) as typeof fetch;
});

afterEach(() => {
  globalThis.fetch = ORIGINAL_FETCH;
  process.exitCode = 0;
});

describe("runShow", () => {
  test("--help prints the events.show help text and skips the network", async () => {
    let fetched = false;
    globalThis.fetch = (async () => {
      fetched = true;
      return new Response("{}");
    }) as typeof fetch;

    const out = captureStdout();
    try {
      await runShow(parseArgv(["--help"]), LOCAL_ENV);
    } finally {
      out.restore();
    }
    const text = out.chunks.join("");
    expect(text).toContain("Usage: localpulse events show <poster_id>");
    expect(fetched).toBe(false);
  });

  test("missing poster_id throws a usage error pointing at --help", async () => {
    await expect(runShow(parseArgv([]), LOCAL_ENV)).rejects.toThrow(
      /Usage: localpulse events show <poster_id>/,
    );
  });

  test("--json emits an event_show envelope with poster_id, event, media", async () => {
    const out = captureStdout();
    try {
      await runShow(parseArgv([POSTER_ID, "--json"]), LOCAL_ENV);
    } finally {
      out.restore();
    }
    const payload = JSON.parse(out.chunks.join(""));
    expect(payload).toMatchObject({
      status: "success",
      code: "event_show",
      poster_id: POSTER_ID,
      event: { title: "Test Event", venue_city: "Amsterdam" },
      media: [{ id: "m1", is_primary: true }],
    });
  });

  test("human render includes the title and the events edit hint", async () => {
    const out = captureStdout();
    try {
      await runShow(parseArgv([POSTER_ID]), LOCAL_ENV);
    } finally {
      out.restore();
    }
    const text = out.chunks.join("");
    expect(text).toContain("Test Event");
    expect(text).toContain(POSTER_ID);
    // The shared render footer teaches users how to mutate; that hint
    // is the discovery path from `show` → `edit --set`.
    expect(text).toContain("--set");
  });

  test("404 from /editable emits a not_found JSON envelope and sets exit 6", async () => {
    globalThis.fetch = (async () =>
      new Response(JSON.stringify({ detail: { code: "not_found", message: "missing" } }), {
        status: 404,
        headers: { "content-type": "application/json" },
      })) as typeof fetch;

    const out = captureStdout();
    try {
      await runShow(parseArgv([POSTER_ID, "--json"]), LOCAL_ENV);
    } finally {
      out.restore();
    }
    const payload = JSON.parse(out.chunks.join("").trim());
    expect(payload).toMatchObject({
      status: "failure",
      code: "not_found",
      exit_code: 6,
      poster_id: POSTER_ID,
    });
    expect(process.exitCode).toBe(6);
  });

  test("rejects unknown / mutate flags so `--set` is hard-routed to events edit", async () => {
    await expect(
      runShow(parseArgv([POSTER_ID, "--set", "title=X"]), LOCAL_ENV),
    ).rejects.toThrow(/--set/);
  });
});
