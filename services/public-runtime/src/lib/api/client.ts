import { createInFlightCache } from '@/lib/inFlightCache';
import {
  type ApiErrorBody,
  buildHeadersKey,
  buildRequestHeaders,
  buildRequestUrl,
  parseApiErrorBody,
  parseResponseBody,
} from './clientRequestUtils';
import { API_DEFAULT_TIMEOUT_MS } from './timeouts';
const inFlightGetRequests = createInFlightCache<unknown>();

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public body?: ApiErrorBody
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

async function request<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = 'GET',
    body,
    headers = {},
    timeout = API_DEFAULT_TIMEOUT_MS,
    params,
    cache,
    signal,
  } = options;

  const url = buildRequestUrl(endpoint, params);
  const requestHeaders = buildRequestHeaders(headers, body);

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
        const errorBody = parseApiErrorBody(text);

        throw new ApiError(
          `API request failed: ${response.status} ${response.statusText}`,
          response.status,
          errorBody
        );
      }

      return await parseResponseBody<T>(response);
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
