import { beforeEach, describe, expect, it, vi } from "vitest";
import { createCliToken, listCliTokens, revokeCliToken } from "./mcp";

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  delete: vi.fn(),
}));

const requireAuthHeadersFromTokenMock = vi.hoisted(() =>
  vi.fn((token: string) => ({ Authorization: `Bearer ${token}` })),
);

vi.mock("./client", () => ({
  api: apiMock,
}));

vi.mock("./session", () => ({
  requireAuthHeadersFromToken: (token: string) =>
    requireAuthHeadersFromTokenMock(token),
}));

describe("cli token api", () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    apiMock.post.mockReset();
    apiMock.delete.mockReset();
    requireAuthHeadersFromTokenMock.mockClear();
  });

  it("lists caller tokens with centralized auth headers", async () => {
    apiMock.get.mockResolvedValue({ tokens: [{ id: "tok-1" }] });

    const tokens = await listCliTokens("token-1");

    expect(tokens).toEqual([{ id: "tok-1" }]);
    expect(apiMock.get).toHaveBeenCalledWith("/cli/tokens", {
      headers: { Authorization: "Bearer token-1" },
    });
    expect(requireAuthHeadersFromTokenMock).toHaveBeenCalledWith("token-1");
  });

  it("creates and revokes tokens with centralized auth headers", async () => {
    apiMock.post.mockResolvedValue({ token: "lp_cli_x", token_id: "tok-2" });
    apiMock.delete.mockResolvedValue({ revoked: true, token_id: "tok-2" });

    await createCliToken("token-2", { name: "CLI" });
    await revokeCliToken("token-2", "tok-2");

    expect(apiMock.post).toHaveBeenCalledWith(
      "/cli/tokens",
      { name: "CLI" },
      { headers: { Authorization: "Bearer token-2" } },
    );
    expect(apiMock.delete).toHaveBeenCalledWith("/cli/tokens/tok-2", {
      headers: { Authorization: "Bearer token-2" },
    });
    expect(requireAuthHeadersFromTokenMock).toHaveBeenCalledTimes(2);
  });
});
