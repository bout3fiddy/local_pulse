export const DEFAULT_API_URL = "https://localpulse.nl";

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
