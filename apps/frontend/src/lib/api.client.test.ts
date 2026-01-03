import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { api, ApiError } from './api/client';

const mockFetch = vi.mocked(fetch);

const createResponse = (options: {
  ok: boolean;
  status?: number;
  statusText?: string;
  headers?: HeadersInit;
  body?: string;
}) => {
  return {
    ok: options.ok,
    status: options.status ?? 200,
    statusText: options.statusText ?? 'OK',
    headers: new Headers(options.headers ?? { 'content-type': 'application/json' }),
    text: () => Promise.resolve(options.body ?? ''),
    json: () => Promise.resolve(options.body ? JSON.parse(options.body) : {}),
  } as Response;
};

describe('api client', () => {
  beforeEach(() => {
    mockFetch.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('throws ApiError on non-ok response', async () => {
    mockFetch.mockResolvedValueOnce(
      createResponse({ ok: false, status: 500, statusText: 'Server Error', body: '{"error":"boom"}' })
    );

    await expect(api.get('/health')).rejects.toMatchObject({
      status: 500,
      body: { error: 'boom' },
    });
  });

  it('handles non-json responses gracefully', async () => {
    mockFetch.mockResolvedValueOnce(
      createResponse({
        ok: true,
        headers: { 'content-type': 'text/plain' },
        body: 'OK',
      })
    );

    const result = await api.get('/plain');
    expect(result).toEqual({});
  });

  it('times out and throws ApiError 408', async () => {
    vi.useFakeTimers();

    mockFetch.mockImplementationOnce((_input, init) => {
      return new Promise((_resolve, reject) => {
        const signal = (init as RequestInit | undefined)?.signal;
        if (signal) {
          signal.addEventListener('abort', () => {
            reject(new DOMException('Aborted', 'AbortError'));
          });
        }
      });
    });

    const promise = api.get('/slow');

    vi.advanceTimersByTime(30000);

    await expect(promise).rejects.toBeInstanceOf(ApiError);
    await expect(promise).rejects.toMatchObject({ status: 408 });
  });
});
