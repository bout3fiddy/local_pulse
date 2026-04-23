import { describe, expect, test } from "bun:test";

import { buildDuplicateEnvelope } from "./publish";

describe("buildDuplicateEnvelope", () => {
  test("promotes only poster_id + event_url from the backend body", () => {
    const env = buildDuplicateEnvelope({
      poster_id: "p1",
      event_url: "/events/amsterdam/e/foo--p1/",
      similarity: 0.95,
      // A future backend field we don't know about yet:
      internal_note: "some server-side hint",
    });
    expect(env.kind).toBe("duplicate_event");
    expect(env.exit_code).toBe(5);
    expect(env.poster_id).toBe("p1");
    expect(env.event_url).toBe("/events/amsterdam/e/foo--p1/");
    // Arbitrary backend keys must NOT leak into the envelope.
    expect(env).not.toHaveProperty("similarity");
    expect(env).not.toHaveProperty("internal_note");
  });

  test("omits event_url when the backend doesn't return one (orphan poster)", () => {
    const env = buildDuplicateEnvelope({ poster_id: "p1" });
    expect(env).not.toHaveProperty("event_url");
    expect(env.remedy).toContain("localpulse search");
    expect(env.remedy).not.toContain("`event_url`");
  });

  test("includes event_url in the remedy hint when present", () => {
    const env = buildDuplicateEnvelope({
      poster_id: "p1",
      event_url: "/events/x/e/y--p1/",
    });
    expect(env.remedy).toContain("`event_url`");
  });

  test("falls back to `unknown` when poster_id is missing or malformed", () => {
    const env = buildDuplicateEnvelope({});
    expect(env.poster_id).toBe("unknown");
    expect(env.message).toContain("unknown");
  });

  test("ignores non-string poster_id / event_url values", () => {
    const env = buildDuplicateEnvelope({
      poster_id: 42 as unknown as string,
      event_url: { href: "x" } as unknown as string,
    });
    expect(env.poster_id).toBe("unknown");
    expect(env).not.toHaveProperty("event_url");
  });

  test("always sets ok:false, duplicate:true, canonical remedy in place", () => {
    const env = buildDuplicateEnvelope({
      poster_id: "p1",
      event_url: "/x/",
    });
    expect(env.ok).toBe(false);
    expect(env.duplicate).toBe(true);
    expect(env.kind).toBe("duplicate_event");
  });
});
