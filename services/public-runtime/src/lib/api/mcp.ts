import { api } from "./client";
import { requireAuthHeadersFromToken } from "./session";

export interface MCPTokenRecord {
  id: string;
  name: string;
  scopes: string[];
  token_prefix: string;
  expires_at: string | null;
  created_at: string | null;
  last_used_at?: string | null;
}

export interface CreateMCPTokenResponse {
  token: string;
  token_id: string;
  name: string;
  scopes: string[];
  token_prefix: string;
  expires_at: string | null;
  created_at: string | null;
}

export async function listMcpTokens(
  accessToken: string,
): Promise<MCPTokenRecord[]> {
  const response = await api.get<{ tokens: MCPTokenRecord[] }>("/cli/tokens", {
    headers: requireAuthHeadersFromToken(accessToken),
  });
  return response.tokens ?? [];
}

export async function createMcpToken(
  accessToken: string,
  payload?: { name?: string },
): Promise<CreateMCPTokenResponse> {
  return api.post<CreateMCPTokenResponse>("/cli/tokens", payload ?? {}, {
    headers: requireAuthHeadersFromToken(accessToken),
  });
}

export async function revokeMcpToken(
  accessToken: string,
  tokenId: string,
): Promise<{ revoked: boolean; token_id: string }> {
  return api.delete<{ revoked: boolean; token_id: string }>(
    `/cli/tokens/${tokenId}`,
    {
      headers: requireAuthHeadersFromToken(accessToken),
    },
  );
}
