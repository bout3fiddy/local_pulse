export function buildAuthHeaders(
  token?: string | null,
  headers: Record<string, string> = {}
): Record<string, string> {
  if (!token) {
    return headers;
  }
  return {
    ...headers,
    Authorization: `Bearer ${token}`,
  };
}
