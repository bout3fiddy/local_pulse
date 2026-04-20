/**
 * Cross-user isolation tests for `useCliTokenManager`.
 *
 * Regression (Codex P1): the plaintext `newToken()` signal persisted
 * across sign-out and sign-in-as-a-different-user on the same `/dev`
 * tab. The token-row fallback then rendered user A's just-minted
 * plaintext secret to user B.
 */

import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { createRoot, createSignal } from "solid-js";
import type { AuthSession, AuthUser } from "@localpulse/api-contracts";

const listCliTokensMock = vi.fn();
const createCliTokenMock = vi.fn();
const revokeCliTokenMock = vi.fn();

vi.mock("@/lib/api/mcp", () => ({
  listCliTokens: (token: string) => listCliTokensMock(token),
  createCliToken: (token: string) => createCliTokenMock(token),
  revokeCliToken: (token: string, id: string) => revokeCliTokenMock(token, id),
}));

vi.mock("@/design-system/primitives/Toast", () => ({
  showToast: vi.fn(),
}));

vi.mock("@/lib/toast/showErrorWithFallback", () => ({
  showErrorWithFallback: vi.fn(
    (_err: unknown, _fallback: string, setter: (message: string) => void) => {
      setter("mock-error");
    },
  ),
}));

import { useCliTokenManager } from "./useMcpTokenManager";

beforeEach(() => {
  listCliTokensMock.mockReset();
  createCliTokenMock.mockReset();
  revokeCliTokenMock.mockReset();
});

afterEach(() => {
  vi.clearAllMocks();
});

const buildUser = (id: string): AuthUser => ({
  id,
  email: `${id}@example.com`,
});

const buildSession = (token: string): AuthSession => ({
  access_token: token,
  expires_at: Date.now() + 60_000,
});

const flush = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

describe("useCliTokenManager — cross-user isolation", () => {
  test("clears newToken and cached tokens when the signed-in user changes", async () => {
    listCliTokensMock.mockResolvedValue([]);
    createCliTokenMock.mockResolvedValue({
      token: "lp_cli_alphaxx_secret-blob-user-a",
      token_id: "tok_a",
      name: "user-a-token",
      scopes: ["publish"],
      token_prefix: "lp_cli_alphaxx",
      expires_at: null,
      created_at: "2026-04-20T00:00:00Z",
    });

    await createRoot(async (dispose) => {
      const [user, setUser] = createSignal<AuthUser | null>(buildUser("user-a"));
      const [session, setSession] = createSignal<AuthSession | null>(
        buildSession("jwt-user-a"),
      );
      const isAuthenticated = () => user() !== null;
      const mgr = useCliTokenManager({ isAuthenticated, session, user });

      await flush();
      await mgr.createToken();
      await flush();

      expect(mgr.newToken()).toBe("lp_cli_alphaxx_secret-blob-user-a");

      // User A signs out — `newToken` must drop immediately.
      setUser(null);
      setSession(null);
      await flush();
      expect(mgr.newToken()).toBeNull();
      expect(mgr.tokens()).toEqual([]);

      // User B signs in — `newToken` stays cleared until user B mints one.
      setUser(buildUser("user-b"));
      setSession(buildSession("jwt-user-b"));
      await flush();
      expect(mgr.newToken()).toBeNull();

      dispose();
    });
  });

  test("does not clear newToken when only the session token rotates for the same user", async () => {
    listCliTokensMock.mockResolvedValue([]);
    createCliTokenMock.mockResolvedValue({
      token: "lp_cli_betaxyz_secret-blob-user-a",
      token_id: "tok_a",
      name: "user-a-token",
      scopes: ["publish"],
      token_prefix: "lp_cli_betaxyz",
      expires_at: null,
      created_at: "2026-04-20T00:00:00Z",
    });

    await createRoot(async (dispose) => {
      const [user] = createSignal<AuthUser | null>(buildUser("user-a"));
      const [session, setSession] = createSignal<AuthSession | null>(
        buildSession("jwt-user-a-v1"),
      );
      const isAuthenticated = () => user() !== null;
      const mgr = useCliTokenManager({ isAuthenticated, session, user });

      await flush();
      await mgr.createToken();
      await flush();

      expect(mgr.newToken()).toBe("lp_cli_betaxyz_secret-blob-user-a");

      // Token rotation for the same user — newToken must survive.
      setSession(buildSession("jwt-user-a-v2"));
      await flush();
      expect(mgr.newToken()).toBe("lp_cli_betaxyz_secret-blob-user-a");

      dispose();
    });
  });
});
