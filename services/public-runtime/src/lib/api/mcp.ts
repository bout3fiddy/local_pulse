import { api } from "./client";
import { requireAuthHeadersFromToken } from "./session";

export interface CliTokenRecord {
  id: string;
  name: string;
  scopes: string[];
  token_prefix: string;
  expires_at: string | null;
  created_at: string | null;
  last_used_at?: string | null;
}

export interface CreateCliTokenResponse {
  token: string;
  token_id: string;
  name: string;
  scopes: string[];
  token_prefix: string;
  expires_at: string | null;
  created_at: string | null;
}

export async function listCliTokens(
  accessToken: string,
): Promise<CliTokenRecord[]> {
  const response = await api.get<{ tokens: CliTokenRecord[] }>("/cli/tokens", {
    headers: requireAuthHeadersFromToken(accessToken),
  });
  return response.tokens ?? [];
}

export async function createCliToken(
  accessToken: string,
  payload?: { name?: string },
): Promise<CreateCliTokenResponse> {
  return api.post<CreateCliTokenResponse>("/cli/tokens", payload ?? {}, {
    headers: requireAuthHeadersFromToken(accessToken),
  });
}

export async function revokeCliToken(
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
