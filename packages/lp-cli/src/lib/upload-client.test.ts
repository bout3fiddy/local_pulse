import { afterEach, describe, expect, it, mock } from "bun:test";

import { CliApiError, verifyCliToken } from "./upload-client";

const ORIGINAL_FETCH = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = ORIGINAL_FETCH;
});

describe("upload-client", () => {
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
      await verifyCliToken(
        "https://localpulse.nl",
        "lp_cli_11111111-1111-4111-8111-111111111111_secret",
      );
      throw new Error("expected verifyCliToken to throw");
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
      verifyCliToken(
        "https://localpulse.nl",
        "lp_cli_11111111-1111-4111-8111-111111111111_secret",
      ),
    ).rejects.toMatchObject({
      message: "API returned a non-JSON error response",
      httpStatus: 502,
      body: { bodySnippet: "<html>bad gateway</html>" },
    });
  });
});
