import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchMediaBlob, uploadIngestionMedia } from './uploads';

const apiMock = vi.hoisted(() => ({
  upload: vi.fn(),
}));

const requireAuthHeadersFromTokenMock = vi.hoisted(() =>
  vi.fn((token: string) => ({ Authorization: `Bearer ${token}` }))
);

const ApiErrorMock = vi.hoisted(
  () =>
    class extends Error {
      status: number;
      body: unknown;

      constructor(message: string, status: number, body?: unknown) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.body = body;
      }
    }
);

vi.mock('./client', () => ({
  api: apiMock,
  ApiError: ApiErrorMock,
}));

vi.mock('./session', () => ({
  requireAuthHeadersFromToken: (token: string) => requireAuthHeadersFromTokenMock(token),
}));

describe('uploads api', () => {
  beforeEach(() => {
    apiMock.upload.mockReset();
    requireAuthHeadersFromTokenMock.mockClear();
  });

  it('uploads ingestion media with required auth headers and default timeout', async () => {
    const response = { poster_id: 'poster-1' };
    apiMock.upload.mockResolvedValueOnce(response);
    const formData = new FormData();

    await expect(uploadIngestionMedia(formData, 'token-1')).resolves.toEqual(response);
    expect(apiMock.upload).toHaveBeenCalledWith('/ingestion/api/v1/upload', formData, {
      headers: { Authorization: 'Bearer token-1' },
      timeout: 120000,
      signal: undefined,
    });
    expect(requireAuthHeadersFromTokenMock).toHaveBeenCalledWith('token-1');
  });

  it('uses custom timeout and signal overrides', async () => {
    const controller = new AbortController();
    apiMock.upload.mockResolvedValueOnce({ poster_id: 'poster-2' });
    const formData = new FormData();

    await uploadIngestionMedia(formData, 'token-2', {
      timeoutMs: 45000,
      signal: controller.signal,
    });

    expect(apiMock.upload).toHaveBeenCalledWith('/ingestion/api/v1/upload', formData, {
      headers: { Authorization: 'Bearer token-2' },
      timeout: 45000,
      signal: controller.signal,
    });
  });

  it('normalizes API errors using detail messages when available', async () => {
    apiMock.upload.mockRejectedValueOnce(
      new ApiErrorMock('Request failed', 422, { detail: 'Invalid media payload' })
    );

    await expect(uploadIngestionMedia(new FormData(), 'token-3')).rejects.toMatchObject({
      name: 'ApiError',
      message: 'Invalid media payload',
      status: 422,
    });
  });

  it('fetches media blobs from URLs', async () => {
    const fetchMock = vi.fn(async () => new Response('test', { status: 200 }));
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch);

    const result = await fetchMediaBlob('https://example.com/media.jpg');

    expect(fetchMock).toHaveBeenCalledWith('https://example.com/media.jpg');
    expect(result).toBeTruthy();
    expect(typeof result.size).toBe('number');
    expect(result.size).toBeGreaterThan(0);
    vi.unstubAllGlobals();
  });
});
