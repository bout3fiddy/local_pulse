import { createInFlightCache } from '@/lib/inFlightCache';

const API_BASE = '/api';
const DEFAULT_TIMEOUT_MS = 30000;
const inFlightGetRequests = createInFlightCache<unknown>();

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public body?: unknown
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  headers?: Record<string, string>;
  timeout?: number;
  params?: Record<string, string>;
  cache?: RequestCache;
  signal?: AbortSignal;
}

function buildUrl(endpoint: string, params?: Record<string, string>): string {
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

function buildHeadersKey(headers: Record<string, string>): string {
  const entries = Object.entries(headers);
  if (entries.length === 0) {
    return '';
  }
  return entries
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, value]) => `${key}:${value}`)
    .join('|');
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get('content-type');
  if (!contentType || !contentType.includes('application/json')) {
    return {} as T;
  }

  return await response.json();
}

async function request<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = 'GET',
    body,
    headers = {},
    timeout = DEFAULT_TIMEOUT_MS,
    params,
    cache,
    signal,
  } = options;

  const url = buildUrl(endpoint, params);

  const requestHeaders: Record<string, string> = {
    Accept: 'application/json',
    ...headers,
  };

  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders['Content-Type'] = 'application/json';
  }

  const inFlightKey = method === 'GET' ? `${url}|${buildHeadersKey(requestHeaders)}` : null;
  if (inFlightKey) {
    const existing = inFlightGetRequests.get(inFlightKey) as Promise<T> | undefined;
    if (existing) {
      return existing;
    }
  }

  const controller = new AbortController();
  let didTimeout = false;
  let abortListener: (() => void) | null = null;

  const timeoutId = setTimeout(() => {
    didTimeout = true;
    controller.abort();
  }, timeout);

  if (signal) {
    if (signal.aborted) {
      controller.abort();
    } else {
      abortListener = () => controller.abort();
      signal.addEventListener('abort', abortListener, { once: true });
    }
  }

  const cleanup = () => {
    clearTimeout(timeoutId);
    if (signal && abortListener) {
      signal.removeEventListener('abort', abortListener);
    }
  };

  const requestPromise = (async () => {
    try {
      const response = await fetch(url, {
        method,
        headers: requestHeaders,
        body:
          body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
        signal: controller.signal,
        cache,
      });

      if (!response.ok) {
        const text = await response.text();
        let errorBody: unknown = text;
        try {
          errorBody = JSON.parse(text);
        } catch {
          // Non-JSON response body; keep raw text.
        }

        throw new ApiError(
          `API request failed: ${response.status} ${response.statusText}`,
          response.status,
          errorBody
        );
      }

      return await handleResponse<T>(response);
    } catch (error) {
      if (error instanceof ApiError) {
        throw error;
      }

      if (error instanceof DOMException && error.name === 'AbortError') {
        if (didTimeout) {
          throw new ApiError('Request timeout', 408);
        }
        throw new ApiError('Request aborted', 499);
      }

      throw new ApiError(error instanceof Error ? error.message : 'Unknown error', 0);
    } finally {
      cleanup();
    }
  })();

  if (inFlightKey) {
    return inFlightGetRequests.track(inFlightKey, requestPromise) as Promise<T>;
  }

  return requestPromise;
}

export const api = {
  get<T>(endpoint: string, options?: Omit<RequestOptions, 'method' | 'body'>): Promise<T> {
    return request<T>(endpoint, { ...options, method: 'GET' });
  },

  post<T>(
    endpoint: string,
    body?: unknown,
    options?: Omit<RequestOptions, 'method' | 'body'>
  ): Promise<T> {
    return request<T>(endpoint, { ...options, method: 'POST', body });
  },

  put<T>(
    endpoint: string,
    body?: unknown,
    options?: Omit<RequestOptions, 'method' | 'body'>
  ): Promise<T> {
    return request<T>(endpoint, { ...options, method: 'PUT', body });
  },

  patch<T>(
    endpoint: string,
    body?: unknown,
    options?: Omit<RequestOptions, 'method' | 'body'>
  ): Promise<T> {
    return request<T>(endpoint, { ...options, method: 'PATCH', body });
  },

  delete<T>(endpoint: string, options?: Omit<RequestOptions, 'method' | 'body'>): Promise<T> {
    return request<T>(endpoint, { ...options, method: 'DELETE' });
  },

  upload<T>(
    endpoint: string,
    formData: FormData,
    options?: Omit<RequestOptions, 'method' | 'body'>
  ): Promise<T> {
    return request<T>(endpoint, { ...options, method: 'POST', body: formData });
  },
};
