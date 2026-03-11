import { afterEach, describe, expect, it, mock } from "bun:test";

import { CliApiError, fetchRunStatus, verifyCliToken } from "./upload-client";

const ORIGINAL_FETCH = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = ORIGINAL_FETCH;
});

describe("upload-client", () => {
  it("calls the CLI run-status endpoint", async () => {
    globalThis.fetch = mock(async (input, init) => {
      expect(String(input)).toBe(
        "https://localpulse.nl/api/v1/runs/00000000-0000-0000-0000-000000000123/status",
      );
      expect(init?.headers).toEqual({
        accept: "application/json",
        authorization: "Bearer lp_cli_11111111-1111-4111-8111-111111111111_secret",
      });

      return new Response(
        JSON.stringify({
          run_id: "00000000-0000-0000-0000-000000000123",
          poster_id: "00000000-0000-0000-0000-000000000123",
          status: "pending_enrichment",
          is_ready: false,
          is_processing: true,
          is_rejected: false,
          rejection_reason: null,
          is_failed: false,
          failed_reason: null,
          title: "Warehouse Session",
          published: true,
          event_url: "https://localpulse.nl/events/warehouse-session",
          terminal: false,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const result = await fetchRunStatus(
      "https://localpulse.nl",
      "lp_cli_11111111-1111-4111-8111-111111111111_secret",
      "00000000-0000-0000-0000-000000000123",
    );

    expect(result).toEqual({
      run_id: "00000000-0000-0000-0000-000000000123",
      poster_id: "00000000-0000-0000-0000-000000000123",
      status: "pending_enrichment",
      is_ready: false,
      is_processing: true,
      is_rejected: false,
      rejection_reason: null,
      is_failed: false,
      failed_reason: null,
      title: "Warehouse Session",
      published: true,
      event_url: "https://localpulse.nl/events/warehouse-session",
      terminal: false,
    });
  });

  it("surfaces structured HTTP errors", async () => {
    globalThis.fetch = mock(async () => {
      return new Response(
        JSON.stringify({
          detail: "Invalid CLI token",
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    try {
      await fetchRunStatus(
        "https://localpulse.nl",
        "lp_cli_11111111-1111-4111-8111-111111111111_secret",
        "00000000-0000-0000-0000-000000000123",
      );
      throw new Error("expected fetchRunStatus to throw");
    } catch (error) {
      expect(error).toBeInstanceOf(CliApiError);
      expect((error as CliApiError).httpStatus).toBe(401);
      expect((error as CliApiError).message).toBe("Invalid CLI token");
    }
  });

  it("fails fast on non-json API error responses", async () => {
    globalThis.fetch = mock(async () => {
      return new Response("<html>bad gateway</html>", {
        status: 502,
        headers: { "Content-Type": "text/html" },
      });
    }) as typeof fetch;

    await expect(
      fetchRunStatus(
        "https://localpulse.nl",
        "lp_cli_11111111-1111-4111-8111-111111111111_secret",
        "00000000-0000-0000-0000-000000000123",
      ),
    ).rejects.toMatchObject({
      message: "API returned a non-JSON error response",
      httpStatus: 502,
      body: { bodySnippet: "<html>bad gateway</html>" },
    });
  });

  it("calls the token verification endpoint", async () => {
    globalThis.fetch = mock(async (input, init) => {
      expect(String(input)).toBe("https://localpulse.nl/api/v1/token/verify");
      expect(init?.headers).toEqual({
        accept: "application/json",
        authorization: "Bearer lp_cli_11111111-1111-4111-8111-111111111111_secret",
      });

      return new Response(
        JSON.stringify({
          authenticated: true,
          email: "user@example.com",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const result = await verifyCliToken(
      "https://localpulse.nl",
      "lp_cli_11111111-1111-4111-8111-111111111111_secret",
    );

    expect(result).toEqual({
      authenticated: true,
      email: "user@example.com",
    });
  });
});
