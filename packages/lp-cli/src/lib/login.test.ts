import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it, mock } from "bun:test";

import { getCredentialsPath, loadStoredCredentials } from "./credentials";
import { loginWithToken } from "./login";

const ORIGINAL_FETCH = globalThis.fetch;
const ORIGINAL_XDG_CONFIG_HOME = process.env.XDG_CONFIG_HOME;

beforeEach(async () => {
  process.env.XDG_CONFIG_HOME = await mkdtemp(join(tmpdir(), "lp-cli-login-"));
});

afterEach(() => {
  globalThis.fetch = ORIGINAL_FETCH;
  process.env.XDG_CONFIG_HOME = ORIGINAL_XDG_CONFIG_HOME;
});

describe("login", () => {
  it("saves credentials even when capabilities fetch fails", async () => {
    let requestCount = 0;
    globalThis.fetch = mock(async (input, init) => {
      requestCount += 1;
      const url = String(input);

      if (url === "https://localpulse.nl/api/v1/token/verify") {
        expect(init?.method).toBe("GET");
        expect(init?.headers).toEqual({
          authorization: "Bearer lp_mcp_11111111-1111-4111-8111-111111111111_secret",
          accept: "application/json",
        });
        return new Response(
          JSON.stringify({
            authenticated: true,
            email: "test@example.com",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url === "https://localpulse.nl/mcp") {
        expect(init?.method).toBe("POST");
        return new Response("temporarily unavailable", {
          status: 503,
          headers: { "Content-Type": "text/plain" },
        });
      }

      throw new Error(`unexpected fetch: ${url}`);
    }) as typeof fetch;

    const result = await loginWithToken(
      "https://localpulse.nl",
      "lp_mcp_11111111-1111-4111-8111-111111111111_secret",
    );

    expect(requestCount).toBe(2);
    expect(result).toMatchObject({
      saved: true,
      api_url: "https://localpulse.nl",
      validation: "authenticated_cli_probe",
      capabilities_version: null,
      credentials_path: getCredentialsPath(),
    });
    expect(await loadStoredCredentials()).toEqual({
      api_url: "https://localpulse.nl",
      token: "lp_mcp_11111111-1111-4111-8111-111111111111_secret",
    });
  });
});
