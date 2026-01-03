import { beforeEach, describe, expect, it, vi } from 'vitest';
import { uploadDraftImage, deleteDraft } from './drafts';

const apiMock = vi.hoisted(() => ({
  upload: vi.fn(),
  delete: vi.fn(),
}));

const authState = vi.hoisted(() => ({ token: 'token-123' as string | null }));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => authState.token,
}));

vi.mock('./client', () => ({
  api: apiMock,
}));

describe('drafts api', () => {
  beforeEach(() => {
    apiMock.upload.mockReset();
    apiMock.delete.mockReset();
    authState.token = 'token-123';
  });

  it('sanitizes filename during draft image upload', async () => {
    apiMock.upload.mockResolvedValueOnce({ image_storage_path: 'user-1/123-evil.png' });

    const file = new File(['content'], 'evil.png', { type: 'image/png' });
    await uploadDraftImage(file, '../../evil.png');

    const [endpoint, formData] = apiMock.upload.mock.calls[0];
    expect(endpoint).toBe('/drafts/image');

    const uploadedFile = (formData as FormData).get('file') as File;
    expect(uploadedFile).toBeInstanceOf(File);
    expect(uploadedFile.name).toBe('evil.png');
  });

  it('deletes drafts via backend API', async () => {
    apiMock.delete.mockResolvedValueOnce(undefined);

    await deleteDraft('draft-1');

    expect(apiMock.delete).toHaveBeenCalledWith(
      '/drafts/draft-1',
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-123' },
      })
    );
  });
});
