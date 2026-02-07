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
    goTrueClientMock.mockImplementation(function () {
      return {
      id: 'auth-client',
      initialize: vi.fn().mockResolvedValue({ error: null }),
      getSession: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
      setSession: vi.fn().mockResolvedValue({ data: { session: null, user: null }, error: null }),
      };
    });

    const { initSupabase, getSupabase } = await loadSupabaseModule();

    const client = await initSupabase();
    const cached = await initSupabase();

    expect(apiMock.get).toHaveBeenCalledWith('/auth/config');
    expect(addPreconnectMock).toHaveBeenCalledWith('https://supabase.test');
    expect(goTrueClientMock).toHaveBeenCalledWith(
      expect.objectContaining({
        url: 'https://supabase.test/auth/v1',
        headers: { apikey: 'anon-key' },
        storageKey: 'sb-supabase-auth-token',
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

  it('restores the session from the pre-init hash when no session exists', async () => {
    const originalHash = window.location.hash;
    window.location.hash = '#access_token=access-123&refresh_token=refresh-456';

    apiMock.get.mockResolvedValue({
      supabase_url: 'https://supabase.test',
      supabase_anon_key: 'anon-key',
    });

    const initialize = vi.fn().mockResolvedValue({ error: null });
    const getSession = vi.fn().mockResolvedValue({ data: { session: null }, error: null });
    const setSession = vi.fn().mockResolvedValue({ data: { session: null, user: null }, error: null });

    goTrueClientMock.mockImplementation(function () {
      return {
        id: 'auth-client',
        initialize,
        getSession,
        setSession,
      };
    });

    const { initSupabase } = await loadSupabaseModule();

    await initSupabase();

    expect(setSession).toHaveBeenCalledWith({
      access_token: 'access-123',
      refresh_token: 'refresh-456',
    });

    window.location.hash = originalHash;
  });

  it('restores the session from the bootstrap hash when location hash is cleared', async () => {
    const originalHash = window.location.hash;
    window.location.hash = '';
    (window as Window & { __LP_AUTH_HASH__?: string }).__LP_AUTH_HASH__ =
      '#access_token=access-abc&refresh_token=refresh-def';

    apiMock.get.mockResolvedValue({
      supabase_url: 'https://supabase.test',
      supabase_anon_key: 'anon-key',
    });

    const initialize = vi.fn().mockResolvedValue({ error: null });
    const getSession = vi.fn().mockResolvedValue({ data: { session: null }, error: null });
    const setSession = vi.fn().mockResolvedValue({ data: { session: null, user: null }, error: null });

    goTrueClientMock.mockImplementation(function () {
      return {
        id: 'auth-client',
        initialize,
        getSession,
        setSession,
      };
    });

    const { initSupabase } = await loadSupabaseModule();

    await initSupabase();

    expect(setSession).toHaveBeenCalledWith({
      access_token: 'access-abc',
      refresh_token: 'refresh-def',
    });

    window.location.hash = originalHash;
  });

  it('requires initialization before access', async () => {
    apiMock.get.mockResolvedValue({
      supabase_url: 'https://supabase.test',
      supabase_anon_key: 'anon-key',
    });
    goTrueClientMock.mockImplementation(function () {
      return {
        id: 'auth-client',
        initialize: vi.fn().mockResolvedValue({ error: null }),
        getSession: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
        setSession: vi.fn().mockResolvedValue({ data: { session: null, user: null }, error: null }),
      };
    });

    const { initSupabase, requireSupabase } = await loadSupabaseModule();

    expect(() => requireSupabase()).toThrow(
      'Supabase client not initialized. Call initSupabase() first.'
    );

    const client = await initSupabase();
    expect(requireSupabase()).toBe(client);
  });
});
