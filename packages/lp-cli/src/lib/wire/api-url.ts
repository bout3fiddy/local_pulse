export const DEFAULT_API_URL = "https://localpulse.nl";
export const DEFAULT_LOCAL_API_URL = "http://localhost:8000";

export function normalizeApiUrl(value?: string | null): string {
  const trimmed = value?.trim();
  if (!trimmed) {
    return DEFAULT_API_URL;
  }

  return trimmed.replace(/\/+$/, "");
}

export function buildApiUrl(apiUrl: string, path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${normalizeApiUrl(apiUrl)}${normalizedPath}`;
}

export function toFrontendBaseUrl(apiUrl: string): string {
  return apiUrl.replace(/\/api\/?$/, "").replace(/\/$/, "");
}

export function draftEditUrl(baseUrl: string, draftId: string): string {
  return `${baseUrl}/publish/edit/${draftId}`;
}

export function isLocalUrl(url: string): boolean {
  try {
    const { hostname } = new URL(url);
    return hostname === "localhost" || hostname === "127.0.0.1" || hostname === "::1";
  } catch {
    return false;
  }
}
