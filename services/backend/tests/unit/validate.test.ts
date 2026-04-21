/**
 * Validation middleware tests.
 *
 * - Golden: a Zod failure produces the 422 error envelope.
 * - Shape: `detail[].loc` is prefixed with the source ('body'|'query'|'path').
 * - Success path attaches parsed data on `c.var.validatedBody`.
 */

import { describe, expect, test } from "bun:test";
import { Hono } from "hono";
import { z } from "zod";

import {
  validateBody,
  validateQuery,
  zodIssuesToValidationDetail,
} from "../../src/middleware/validate";

describe("zodIssuesToValidationDetail", () => {
  test("translates a missing-field issue to the 422 detail shape", () => {
    const schema = z.object({ name: z.string().min(1) });
    const parsed = schema.safeParse({ name: "" });
    expect(parsed.success).toBe(false);
    if (parsed.success) return;
    const detail = zodIssuesToValidationDetail(
      parsed.error.issues,
      "body",
      { name: "" },
    );
    expect(detail).toHaveLength(1);
    expect(detail[0].loc).toEqual(["body", "name"]);
    expect(detail[0].type).toBe("value_error.any_str.min_length");
    expect(typeof detail[0].msg).toBe("string");
    expect(detail[0].input).toEqual({ name: "" });
  });

  test("golden: nested path reports `loc: ['body','nested','field']`", () => {
    const schema = z.object({
      nested: z.object({ field: z.number().int() }),
    });
    const parsed = schema.safeParse({ nested: { field: "oops" } });
    if (parsed.success) throw new Error("expected failure");
    const detail = zodIssuesToValidationDetail(
      parsed.error.issues,
      "body",
      {},
    );
    expect(detail[0].loc).toEqual(["body", "nested", "field"]);
    expect(detail[0].type).toBe("type_error");
  });
});

describe("validateBody middleware", () => {
  test("422 when body fails validation", async () => {
    const app = new Hono();
    app.post(
      "/x",
      validateBody(z.object({ n: z.number().int() })),
      (c) => c.json({ ok: true }),
    );
    const res = await app.request("/x", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ n: "nope" }),
    });
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: unknown[];
    };
    expect(typeof body.detail).toBe("string");
    expect(Array.isArray(body.validation_issues)).toBe(true);
    expect(body.validation_issues.length).toBeGreaterThan(0);
    const first = body.validation_issues[0] as {
      loc: string[];
      msg: string;
      type: string;
    };
    expect(first.loc[0]).toBe("body");
    expect(typeof first.msg).toBe("string");
    expect(typeof first.type).toBe("string");
  });

  test("parsed data attached to c.var.validatedBody", async () => {
    const app = new Hono<{ Variables: { validatedBody: { n: number } } }>();
    app.post(
      "/x",
      validateBody(z.object({ n: z.number().int() })),
      (c) => c.json({ n: c.get("validatedBody").n }),
    );
    const res = await app.request("/x", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ n: 42 }),
    });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ n: 42 });
  });

  test("422 when body is invalid JSON", async () => {
    const app = new Hono();
    app.post(
      "/x",
      validateBody(z.object({ n: z.number() })),
      (c) => c.json({ ok: true }),
    );
    const res = await app.request("/x", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{not json",
    });
    expect(res.status).toBe(422);
  });
});

describe("validateQuery middleware", () => {
  test("422 reports `loc: ['query', ...]` on failure", async () => {
    const app = new Hono();
    app.get(
      "/x",
      validateQuery(
        z.object({
          limit: z.coerce.number().int().min(1).max(100),
        }),
      ),
      (c) => c.json({ ok: true }),
    );
    const res = await app.request("/x?limit=9999");
    expect(res.status).toBe(422);
    const body = (await res.json()) as {
      detail: string;
      validation_issues: Array<{ loc: (string | number)[] }>;
    };
    expect(typeof body.detail).toBe("string");
    expect(body.validation_issues[0].loc[0]).toBe("query");
    expect(body.validation_issues[0].loc[1]).toBe("limit");
  });
});
