import { afterEach, beforeEach, describe, expect, it } from "bun:test";
import { POST } from "./revalidate";

const ORIGINAL_REVALIDATE_TOKEN = process.env.SEO_REVALIDATE_TOKEN;

function restoreToken(): void {
  if (typeof ORIGINAL_REVALIDATE_TOKEN === "string") {
    process.env.SEO_REVALIDATE_TOKEN = ORIGINAL_REVALIDATE_TOKEN;
    return;
  }
  delete process.env.SEO_REVALIDATE_TOKEN;
}

function buildRequest(path: string, token?: string): Request {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return new Request("http://localhost/__seo/revalidate", {
    method: "POST",
    headers,
    body: JSON.stringify({ path }),
  });
}

describe("POST /__seo/revalidate", () => {
  beforeEach(() => {
    delete process.env.SEO_REVALIDATE_TOKEN;
  });

  afterEach(() => {
    restoreToken();
  });

  it("returns 503 when no revalidation token is configured", async () => {
    const response = await POST({
      request: buildRequest("/events/e/test-event/"),
    });

    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ error: "Revalidation token is not configured" });
  });

  it("returns 401 when Authorization token is missing or invalid", async () => {
    process.env.SEO_REVALIDATE_TOKEN = "secret-token";

    const missingAuthResponse = await POST({
      request: buildRequest("/events/e/test-event/"),
    });
    expect(missingAuthResponse.status).toBe(401);

    const invalidAuthResponse = await POST({
      request: buildRequest("/events/e/test-event/", "wrong-token"),
    });
    expect(invalidAuthResponse.status).toBe(401);
  });

  it("accepts authorized invalidation requests", async () => {
    process.env.SEO_REVALIDATE_TOKEN = "secret-token";

    const response = await POST({
      request: buildRequest("/events/e/test-event/", "secret-token"),
    });

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({
      ok: true,
      path: "/events/e/test-event/",
      invalidated: false,
    });
  });
});
