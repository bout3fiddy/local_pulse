import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
}));

const addPreconnectMock = vi.hoisted(() => vi.fn());
const goTrueClientMock = vi.hoisted(() => vi.fn());

vi.mock('@/lib/api', () => ({
  api: apiMock,
}));

vi.mock('@/utils/resourceHints', () => ({
  addPreconnect: (url: string) => addPreconnectMock(url),
}));

vi.mock('@supabase/auth-js', () => ({
  GoTrueClient: goTrueClientMock,
}));

const loadSupabaseModule = async () => import('./supabase');

describe('supabase client', () => {
  beforeEach(() => {
    vi.resetModules();
    apiMock.get.mockReset();
    addPreconnectMock.mockReset();
    goTrueClientMock.mockReset();
  });

  it('initializes and caches the supabase client', async () => {
    apiMock.get.mockResolvedValue({
      supabase_url: 'https://supabase.test',
      supabase_anon_key: 'anon-key',
    });
    goTrueClientMock.mockImplementation(() => ({ id: 'auth-client' }));

    const { initSupabase, getSupabase } = await loadSupabaseModule();

    const client = await initSupabase();
    const cached = await initSupabase();

    expect(apiMock.get).toHaveBeenCalledWith('/auth/config');
    expect(addPreconnectMock).toHaveBeenCalledWith('https://supabase.test');
    expect(goTrueClientMock).toHaveBeenCalledWith(
      expect.objectContaining({
        url: 'https://supabase.test/auth/v1',
        headers: { apikey: 'anon-key' },
      })
    );
    expect(cached).toBe(client);
    expect(getSupabase()).toBe(client);
  });

  it('throws when auth config is missing keys', async () => {
    apiMock.get.mockResolvedValue({
      supabase_url: '',
      supabase_anon_key: '',
    });

    const { initSupabase } = await loadSupabaseModule();

    await expect(initSupabase()).rejects.toThrow(
      'Invalid auth configuration: missing Supabase credentials'
    );
  });

  it('requires initialization before access', async () => {
    apiMock.get.mockResolvedValue({
      supabase_url: 'https://supabase.test',
      supabase_anon_key: 'anon-key',
    });
    goTrueClientMock.mockImplementation(() => ({ id: 'auth-client' }));

    const { initSupabase, requireSupabase } = await loadSupabaseModule();

    expect(() => requireSupabase()).toThrow(
      'Supabase client not initialized. Call initSupabase() first.'
    );

    const client = await initSupabase();
    expect(requireSupabase()).toBe(client);
  });
});
