import { describe, expect, test } from "bun:test";
import { Hono } from "hono";

import type { AppEnv } from "../../src/app/createApp";
import type { PostgresClient } from "../../src/db/pool";
import { registerCountRoutes } from "../../src/routes/counts";

const BROWSER = "Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) Safari/604.1";
const BODY = { action: "ticket_click", city: "utrecht", source: "cafe-1" };

async function post(body: unknown, headers: Record<string, string> = {}, fail = false) {
  const calls: unknown[][] = [];
  const sql = {
    unsafe: async (_query: string, params: unknown[]) => {
      if (fail) throw new Error("database is down");
      calls.push(params);
      return [];
    },
  } as unknown as PostgresClient;
  const app = new Hono<AppEnv>();
  registerCountRoutes(app, () => sql);
  const res = await app.request("/api/count", {
    method: "POST",
    headers: { "Content-Type": "application/json", "User-Agent": BROWSER, ...headers },
    body: JSON.stringify(body),
  });
  return { status: res.status, calls };
}

describe("POST /api/count", () => {
  test("counts an action, with only action, city and source", async () => {
    const { status, calls } = await post(BODY);
    expect(status).toBe(204);
    expect(calls).toEqual([["ticket_click", "utrecht", "cafe-1", 5000]]);
  });

  test("a page without a city is stored with an empty city", async () => {
    const { calls } = await post({ ...BODY, city: null });
    expect(calls[0]?.[1]).toBe("");
  });

  test("skips crawlers, missing user agents and other sites", async () => {
    const skipped: Record<string, string>[] = [
      { "User-Agent": "Googlebot/2.1" },
      { "User-Agent": "" },
      { "Sec-Fetch-Site": "cross-site" },
    ];
    for (const headers of skipped) {
      const { status, calls } = await post(BODY, headers);
      expect(status).toBe(204);
      expect(calls).toEqual([]);
    }
  });

  test("refuses unknown actions, extra fields and free text", async () => {
    for (const body of [
      { ...BODY, action: "feed_fetch" },
      { ...BODY, email: "a@b.nl" },
      { ...BODY, source: "two words" },
    ]) {
      expect((await post(body)).status).toBe(422);
    }
  });

  test("a database error does not reach the visitor", async () => {
    expect((await post(BODY, {}, true)).status).toBe(204);
  });
});
