import { beforeEach, describe, expect, it, vi } from 'vitest';
import { markOnboardingPrompted, updateUserProfile, uploadUserAvatar } from './users';

const apiMock = vi.hoisted(() => ({
  post: vi.fn(),
  put: vi.fn(),
  upload: vi.fn(),
}));

const buildAuthHeadersMock = vi.hoisted(() =>
  vi.fn((token?: string) => (token ? { Authorization: `Bearer ${token}` } : {}))
);

vi.mock('@/lib/api', () => ({
  api: apiMock,
}));

vi.mock('./auth', () => ({
  buildAuthHeaders: (token?: string) => buildAuthHeadersMock(token),
}));

describe('users api', () => {
  beforeEach(() => {
    apiMock.post.mockReset();
    apiMock.put.mockReset();
    apiMock.upload.mockReset();
    buildAuthHeadersMock.mockClear();
  });

  it('updates profile with auth headers', async () => {
    apiMock.put.mockResolvedValueOnce({ display_name: 'Name', avatar_url: null, cities: [] });

    const result = await updateUserProfile({ display_name: 'Name', cities: [] }, 'token-1');

    expect(apiMock.put).toHaveBeenCalledWith(
      '/users/profile',
      { display_name: 'Name', cities: [] },
      { headers: { Authorization: 'Bearer token-1' } }
    );
    expect(result.display_name).toBe('Name');
  });

  it('uploads avatar as form data', async () => {
    apiMock.upload.mockResolvedValueOnce({ avatar_path: 'path', avatar_url: 'url' });
    const file = new File(['content'], 'avatar.jpg', { type: 'image/jpeg' });

    const result = await uploadUserAvatar(file, 'token-2');

    const [endpoint, formData] = apiMock.upload.mock.calls[0];
    expect(endpoint).toBe('/users/avatar');
    expect(formData).toBeInstanceOf(FormData);
    expect(result.avatar_url).toBe('url');
  });

  it('marks onboarding prompted with auth headers', async () => {
    apiMock.post.mockResolvedValueOnce({ onboarding_prompted_at: '2024-01-01T00:00:00.000Z' });

    const result = await markOnboardingPrompted('token-3');

    expect(apiMock.post).toHaveBeenCalledWith(
      '/users/onboarding/prompted',
      undefined,
      { headers: { Authorization: 'Bearer token-3' } }
    );
    expect(result.onboarding_prompted_at).toBe('2024-01-01T00:00:00.000Z');
  });
});
