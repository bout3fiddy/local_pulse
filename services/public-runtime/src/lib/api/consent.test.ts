import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchConsentStatus, updateConsentPreferences } from './consent';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}));

vi.mock('./client', () => ({
  api: apiMock,
}));

describe('consent api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    apiMock.post.mockReset();
  });

  it('fetches consent status', async () => {
    apiMock.get.mockResolvedValueOnce({ status: 'ok' });

    const result = await fetchConsentStatus();

    expect(apiMock.get).toHaveBeenCalledWith('/consent');
    expect(result).toEqual({ status: 'ok' });
  });

  it('updates consent preferences', async () => {
    apiMock.post.mockResolvedValueOnce({ status: 'ok' });

    const result = await updateConsentPreferences({ analytics: 'none' });

    expect(apiMock.post).toHaveBeenCalledWith('/consent', { analytics: 'none' });
    expect(result).toEqual({ status: 'ok' });
  });
});
