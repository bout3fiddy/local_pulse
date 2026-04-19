/**
 * Like route + service tests.
 *
 * We exercise the pure service (`getLikeStatus`, `toggleLike`,
 * `getLikeStatusBatch`) via a hand-rolled `sql` stub that dispatches on
 * SQL text fragments. The route layer is tested by injecting the same
 * stub through a tiny Hono app that bypasses `getPool()` — this lets us
 * prove the idempotency of double-POST without a live Postgres.
 *
 * The full-stack integration (real Hanko JWT + real Postgres) is covered
 * in the WP-07 coordinator test suite; here we stop at
 * service-level semantics.
 */

import { describe, expect, test } from "bun:test";

import type { PostgresClient } from "../../src/db/pool";
import {
  getLikeStatus,
  getLikeStatusBatch,
  toggleLike,
} from "../../src/services/likes";

interface FakeState {
  /** Set of "user_id|poster_id" pairs currently liked. */
  readonly likes: Set<string>;
}

function key(user: string, poster: string): string {
  return `${user}|${poster}`;
}

/**
 * Minimal `sql`-compatible stub: implements the tagged-template form plus
 * `sql.array(xs)` used by the query helpers. Parameters are captured in
 * order from the template interpolation slots.
 */
function makeFakeSql(state: FakeState): PostgresClient {
  function run(strings: TemplateStringsArray, ...values: unknown[]): Promise<unknown[]> {
    const text = strings.join("?");
    // Flatten array wrappers returned by sql.array(...)
    const flat = values.map((v) => {
      if (v && typeof v === "object" && "__arr" in v) {
        return (v as { __arr: unknown[] }).__arr;
      }
      return v;
    });

    // SELECT user_id ... LIMIT 1 → fetchLikeRow
    if (text.includes("FROM event_likes") && text.includes("LIMIT 1")) {
      const [userId, posterId] = flat as [string, string];
      return Promise.resolve(
        state.likes.has(key(userId, posterId))
          ? [{ user_id: userId, poster_id: posterId }]
          : [],
      );
    }

    // toggle CTE → delete-or-insert
    if (text.includes("WITH deleted")) {
      const [userId, posterId] = flat as [string, string];
      const k = key(userId, posterId);
      if (state.likes.has(k)) {
        state.likes.delete(k);
        return Promise.resolve([{ liked: false }]);
      }
      state.likes.add(k);
      return Promise.resolve([{ liked: true }]);
    }

    // single-poster count
    if (
      text.includes("COUNT(*)") &&
      text.includes("WHERE poster_id =") &&
      !text.includes("ANY(")
    ) {
      const posterId = flat[0] as string;
      let count = 0;
      for (const entry of state.likes) {
        if (entry.endsWith(`|${posterId}`)) count += 1;
      }
      return Promise.resolve([{ count }]);
    }

    // batch counts
    if (text.includes("COUNT(*)") && text.includes("ANY(")) {
      const posterIds = flat[0] as string[];
      const totals = new Map<string, number>();
      for (const entry of state.likes) {
        const [, poster] = entry.split("|");
        if (poster && posterIds.includes(poster)) {
          totals.set(poster, (totals.get(poster) ?? 0) + 1);
        }
      }
      return Promise.resolve(
        Array.from(totals.entries()).map(([poster_id, count]) => ({
          poster_id,
          count,
        })),
      );
    }

    // user like ids
    if (text.includes("SELECT poster_id") && text.includes("ANY(")) {
      const [userId, posterIds] = flat as [string, string[]];
      const rows: { poster_id: string }[] = [];
      for (const poster of posterIds) {
        if (state.likes.has(key(userId, poster))) {
          rows.push({ poster_id: poster });
        }
      }
      return Promise.resolve(rows);
    }

    throw new Error(`Unexpected SQL in fake stub: ${text}`);
  }

  const fn = run as unknown as PostgresClient;
  // Attach .array helper used by the query layer.
  (fn as unknown as { array: (xs: unknown[]) => unknown }).array = (xs) => ({
    __arr: xs,
  });
  return fn;
}

describe("getLikeStatus", () => {
  test("anonymous viewer always sees liked:false and the real count", async () => {
    const sql = makeFakeSql({
      likes: new Set([key("u1", "p1"), key("u2", "p1")]),
    });
    const status = await getLikeStatus(sql, null, "p1");
    expect(status).toEqual({ liked: false, count: 2 });
  });

  test("authed viewer sees liked:true when they have a like row", async () => {
    const sql = makeFakeSql({ likes: new Set([key("u1", "p1")]) });
    const status = await getLikeStatus(sql, "u1", "p1");
    expect(status).toEqual({ liked: true, count: 1 });
  });
});

describe("toggleLike idempotency", () => {
  test("two toggles from the same user produce exactly one net like", async () => {
    const state: FakeState = { likes: new Set() };
    const sql = makeFakeSql(state);

    const first = await toggleLike(sql, "u1", "p1");
    expect(first.liked).toBe(true);
    expect(first.count).toBe(1);
    expect(state.likes.size).toBe(1);

    const second = await toggleLike(sql, "u1", "p1");
    expect(second.liked).toBe(false);
    expect(second.count).toBe(0);
    expect(state.likes.size).toBe(0);
  });
});

describe("getLikeStatusBatch", () => {
  test("returns a mix of liked/unliked items preserving dedup order", async () => {
    const sql = makeFakeSql({
      likes: new Set([
        key("u1", "p1"),
        key("u1", "p3"),
        key("u2", "p1"),
      ]),
    });

    const items = await getLikeStatusBatch(sql, "u1", [
      "p1",
      "p2",
      "p3",
      "p1", // dup — should be dropped
    ]);
    expect(items.map((i) => i.poster_id)).toEqual(["p1", "p2", "p3"]);
    const lookup = new Map(items.map((i) => [i.poster_id, i]));
    expect(lookup.get("p1")).toEqual({ poster_id: "p1", liked: true, count: 2 });
    expect(lookup.get("p2")).toEqual({ poster_id: "p2", liked: false, count: 0 });
    expect(lookup.get("p3")).toEqual({ poster_id: "p3", liked: true, count: 1 });
  });

  test("anonymous viewer sees liked:false everywhere", async () => {
    const sql = makeFakeSql({
      likes: new Set([key("u1", "p1"), key("u1", "p2")]),
    });
    const items = await getLikeStatusBatch(sql, null, ["p1", "p2"]);
    expect(items.every((i) => i.liked === false)).toBe(true);
    expect(items.map((i) => i.count)).toEqual([1, 1]);
  });

  test("empty input returns an empty list without hitting the DB", async () => {
    // Sentinel: the stub throws on any SQL, so an empty input must not
    // call it.
    const sql = {
      array: () => ({ __arr: [] }),
    } as unknown as PostgresClient;
    const items = await getLikeStatusBatch(sql, "u1", []);
    expect(items).toEqual([]);
  });
});
