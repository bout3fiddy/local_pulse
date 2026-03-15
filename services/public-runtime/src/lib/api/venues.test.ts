import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchVenueSuggestions } from './venues';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
}));

const buildAuthHeadersMock = vi.hoisted(() =>
  vi.fn((token?: string) => (token ? { Authorization: `Bearer ${token}` } : {}))
);

const authState = vi.hoisted(() => ({ token: 'token-123' as string | null }));

vi.mock('./client', () => ({
  api: apiMock,
}));

vi.mock('./auth', () => ({
  buildAuthHeaders: (token?: string) => buildAuthHeadersMock(token),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => authState.token,
  isAuthBypassed: () => false,
}));

describe('venues api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    buildAuthHeadersMock.mockClear();
    authState.token = 'token-123';
  });

  it('throws when unauthenticated', async () => {
    authState.token = null;

    await expect(fetchVenueSuggestions('club')).rejects.toThrow('Not authenticated');
  });

  it('requests venue suggestions with auth headers', async () => {
    apiMock.get.mockResolvedValueOnce({ suggestions: [{ label: 'Venue', address: 'Street', name: null, place_id: null, google_maps_uri: null, provider: null }] });

    const result = await fetchVenueSuggestions('club');

    expect(apiMock.get).toHaveBeenCalledWith('/venues/autocomplete', {
      headers: { Authorization: 'Bearer token-123' },
      params: { query: 'club' },
    });
    expect(result).toHaveLength(1);
  });
});
