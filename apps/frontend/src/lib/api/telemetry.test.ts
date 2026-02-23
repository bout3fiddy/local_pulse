import { beforeEach, describe, expect, it, vi } from 'vitest';
import { deleteTelemetry, trackProductTelemetry } from './telemetry';

const apiMock = vi.hoisted(() => ({
  post: vi.fn(),
}));

const authHeadersFromOptionalTokenMock = vi.hoisted(() =>
  vi.fn((token?: string) => (token ? { Authorization: `Bearer ${token}` } : {}))
);

vi.mock('./client', () => ({
  api: apiMock,
}));

vi.mock('./session', () => ({
  authHeadersFromOptionalToken: (token?: string) => authHeadersFromOptionalTokenMock(token),
}));

describe('telemetry api', () => {
  beforeEach(() => {
    apiMock.post.mockReset();
    authHeadersFromOptionalTokenMock.mockClear();
  });

  it('posts product telemetry with optional auth headers', async () => {
    apiMock.post.mockResolvedValue(undefined);

    await trackProductTelemetry({ event_name: 'event_viewed', route: '/' }, 'token-1');
    expect(apiMock.post).toHaveBeenCalledWith(
      '/events/telemetry',
      { event_name: 'event_viewed', route: '/' },
      { headers: { Authorization: 'Bearer token-1' } }
    );
    expect(authHeadersFromOptionalTokenMock).toHaveBeenCalledWith('token-1');
  });

  it('posts telemetry delete requests with optional auth headers', async () => {
    apiMock.post.mockResolvedValue(undefined);

    await deleteTelemetry({ anon_id: 'anon-1' }, 'token-2');
    expect(apiMock.post).toHaveBeenCalledWith(
      '/events/telemetry/delete',
      { anon_id: 'anon-1' },
      { headers: { Authorization: 'Bearer token-2' } }
    );
    expect(authHeadersFromOptionalTokenMock).toHaveBeenCalledWith('token-2');
  });
});
