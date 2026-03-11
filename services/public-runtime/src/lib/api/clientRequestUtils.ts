const API_BASE = '/api';

export type ApiErrorBody =
  | string
  | {
      detail?: string;
      error?: string;
      [key: string]: unknown;
    };

export function buildRequestUrl(endpoint: string, params?: Record<string, string>): string {
  const isAbsoluteUrl = endpoint.startsWith('http://') || endpoint.startsWith('https://');
  const isRootPath = endpoint.startsWith(API_BASE) || endpoint.startsWith('/ingestion');
  const base = isAbsoluteUrl || isRootPath ? endpoint : `${API_BASE}${endpoint}`;

  if (!params || Object.keys(params).length === 0) {
    return base;
  }

  const url = isAbsoluteUrl ? new URL(base) : new URL(base, window.location.origin);
  Object.entries(params).forEach(([key, value]) => {
    url.searchParams.append(key, value);
  });
  return url.toString();
}

export function buildRequestHeaders(
  headers: Record<string, string>,
  body: unknown
): Record<string, string> {
  const requestHeaders: Record<string, string> = {
    Accept: 'application/json',
    ...headers,
  };

  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders['Content-Type'] = 'application/json';
  }

  return requestHeaders;
}

export function buildHeadersKey(headers: Record<string, string>): string {
  const entries = Object.entries(headers);
  if (entries.length === 0) {
    return '';
  }

  return entries
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, value]) => `${key}:${value}`)
    .join('|');
}

export async function parseResponseBody<T>(response: Response): Promise<T> {
  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get('content-type');
  if (!contentType || !contentType.includes('application/json')) {
    return {} as T;
  }

  return await response.json();
}

export function parseApiErrorBody(rawBody: string): ApiErrorBody | undefined {
  if (!rawBody.trim()) {
    return undefined;
  }

  try {
    const parsed = JSON.parse(rawBody) as unknown;
    if (typeof parsed === 'string') {
      return parsed;
    }
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as ApiErrorBody;
    }
    return rawBody;
  } catch {
    // Non-JSON response body; keep raw text.
    return rawBody;
  }
}
