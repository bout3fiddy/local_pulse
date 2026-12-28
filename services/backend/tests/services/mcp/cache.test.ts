import { describe, expect, test } from "bun:test";

import {
  type CachedToolPayload,
  McpToolCache,
  buildToolCacheKey,
} from "../../../src/services/mcp/cache";

function samplePayload(label: string): CachedToolPayload {
  return {
    structuredContent: { label },
    content: [{ type: "text", text: label }],
    isError: false,
  };
}

describe("buildToolCacheKey", () => {
  test("produces the same key regardless of object key order", () => {
    const a = buildToolCacheKey("localpulse.events.list", {
      city: "utrecht",
      limit: 20,
      free: true,
    });
    const b = buildToolCacheKey("localpulse.events.list", {
      free: true,
      limit: 20,
      city: "utrecht",
    });
    expect(a).toBe(b);
  });

  test("ignores undefined properties and distinguishes different tools", () => {
    const a = buildToolCacheKey("localpulse.events.list", {
      city: "utrecht",
      kind: undefined,
    });
    const b = buildToolCacheKey("localpulse.events.list", {
      city: "utrecht",
    });
    const c = buildToolCacheKey("localpulse.cities.list", {
      city: "utrecht",
    });
    expect(a).toBe(b);
    expect(a).not.toBe(c);
  });
});

describe("McpToolCache", () => {
  test("returns cached value before TTL and expires after TTL", () => {
    let clock = 1_000;
    const cache = new McpToolCache({
      ttlMs: 60_000,
      maxEntries: 10,
      now: () => clock,
    });

    const payload = samplePayload("utrecht");
    cache.set("k1", payload);
    expect(cache.get("k1")).toEqual(payload);

    clock += 59_999;
    expect(cache.get("k1")).toEqual(payload);

    clock += 1;
    expect(cache.get("k1")).toBeUndefined();
    expect(cache.size).toBe(0);
  });

  test("evicts oldest entry when maxEntries is exceeded", () => {
    const cache = new McpToolCache({ ttlMs: 60_000, maxEntries: 2 });
    cache.set("k1", samplePayload("one"));
    cache.set("k2", samplePayload("two"));
    cache.set("k3", samplePayload("three"));

    expect(cache.size).toBe(2);
    expect(cache.get("k1")).toBeUndefined();
    expect(cache.get("k2")).toEqual(samplePayload("two"));
    expect(cache.get("k3")).toEqual(samplePayload("three"));
  });
});
