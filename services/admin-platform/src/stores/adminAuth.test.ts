import { describe, expect, it, vi } from 'vitest';

const apiGet = vi.fn();

vi.mock('@/lib/api', () => ({
  apiGet,
}));

describe('initAdminAuth', () => {
  it('clears loading and surfaces the error when auth config fetch fails', async () => {
    apiGet.mockRejectedValue(new Error('Auth config unavailable'));

    const { initAdminAuth, getAdminAuthState } = await import('./adminAuth');

    await initAdminAuth();

    const state = getAdminAuthState();
    expect(state.loading).toBe(false);
    expect(state.error).toBe('Auth config unavailable');
  });
});
