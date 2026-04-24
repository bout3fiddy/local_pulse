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
    expect(env.code).toBe("duplicate_already_published");
    expect(env.exit_code).toBe(5);
    expect(env.existing_resource_id).toBe("p1");
    expect(env.existing_event_url).toBe("/events/amsterdam/e/foo--p1/");
    // Arbitrary backend keys must NOT leak into the envelope.
    expect(env).not.toHaveProperty("similarity");
    expect(env).not.toHaveProperty("internal_note");
    // The old field name is gone — agents must read `existing_event_url`.
    expect(env).not.toHaveProperty("event_url");
    expect(env).not.toHaveProperty("poster_id");
  });

  test("three independent failure signals all say 'not a publish' (regression for 2026-04-24 Haiku misread)", () => {
    // The load-bearing guarantee of WP-06: status, code, and
    // next_action.action all redundantly signal failure so a weakly-
    // instructed agent that branches on any one of them still sees
    // "do not claim success." `published_new: false` reinforces it.
    const env = buildDuplicateEnvelope({
      poster_id: "p1",
      event_url: "/events/amsterdam/e/foo--p1/",
    });
    expect(env.status).toBe("failure");
    expect(env.code).toBe("duplicate_already_published");
    expect(env.next_action).toMatchObject({
      action: "skip",
      reason: "duplicate",
      existing_resource_id: "p1",
      existing_url: "/events/amsterdam/e/foo--p1/",
    });
    expect(env.published_new).toBe(false);
  });

  test("sets existing_event_url to null when the backend doesn't return one (orphan poster)", () => {
    const env = buildDuplicateEnvelope({ poster_id: "p1" });
    expect(env.existing_event_url).toBeNull();
    expect(env.next_action).toMatchObject({
      action: "skip",
      reason: "duplicate",
      existing_resource_id: "p1",
      existing_url: null,
    });
  });

  test("falls back to `unknown` when poster_id is missing or malformed", () => {
    const env = buildDuplicateEnvelope({});
    expect(env.existing_resource_id).toBe("unknown");
    expect(env.message).toContain("unknown");
  });

  test("ignores non-string poster_id / event_url values", () => {
    const env = buildDuplicateEnvelope({
      poster_id: 42 as unknown as string,
      event_url: { href: "x" } as unknown as string,
    });
    expect(env.existing_resource_id).toBe("unknown");
    expect(env.existing_event_url).toBeNull();
  });

  test("always sets status=failure, published_new=false, skip next_action", () => {
    const env = buildDuplicateEnvelope({
      poster_id: "p1",
      event_url: "/x/",
    });
    expect(env.status).toBe("failure");
    expect(env.published_new).toBe(false);
    expect(env.code).toBe("duplicate_already_published");
    expect((env.next_action as Record<string, unknown>).action).toBe("skip");
  });
});
