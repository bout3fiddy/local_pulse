import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  uploadDraftImage,
  deleteDraft,
  fetchDrafts,
  createDraft,
  updateDraft,
  retryDraft,
  getDraftImageUrl,
} from './drafts';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  patch: vi.fn(),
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
    apiMock.get.mockReset();
    apiMock.post.mockReset();
    apiMock.patch.mockReset();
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

  it('throws when missing access token', async () => {
    authState.token = null;

    await expect(fetchDrafts()).rejects.toThrow('Not authenticated');
  });

  it('fetches and mutates drafts with auth headers', async () => {
    apiMock.get.mockResolvedValueOnce([]);
    apiMock.post.mockResolvedValueOnce({ id: 'draft-1' });
    apiMock.patch.mockResolvedValueOnce({ id: 'draft-1', status: 'ready' });
    apiMock.post.mockResolvedValueOnce({ id: 'draft-1', status: 'processing' });

    await fetchDrafts();
    await createDraft({ status: 'uploading' });
    await updateDraft('draft-1', { status: 'ready' });
    await retryDraft('draft-1');

    expect(apiMock.get).toHaveBeenCalledWith('/drafts', expect.any(Object));
    expect(apiMock.post).toHaveBeenCalledWith(
      '/drafts',
      { status: 'uploading' },
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-123' },
      })
    );
    expect(apiMock.patch).toHaveBeenCalledWith(
      '/drafts/draft-1',
      { status: 'ready' },
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-123' },
      })
    );
    expect(apiMock.post).toHaveBeenCalledWith(
      '/drafts/draft-1/retry',
      null,
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-123' },
      })
    );
  });

  it('fetches draft image URL', async () => {
    apiMock.get.mockResolvedValueOnce({ signed_url: 'https://signed', expires_in: 60 });

    const result = await getDraftImageUrl('draft-9');

    expect(apiMock.get).toHaveBeenCalledWith(
      '/drafts/draft-9/image-url',
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-123' },
      })
    );
    expect(result).toBe('https://signed');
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
