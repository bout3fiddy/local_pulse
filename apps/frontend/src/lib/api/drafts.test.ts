import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createDraft, fetchDrafts, retryDraft, updateDraft } from './drafts';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  patch: vi.fn(),
}));

const buildAuthHeadersMock = vi.hoisted(() =>
  vi.fn((token: string) => ({ Authorization: `Bearer ${token}` }))
);

vi.mock('./client', () => ({
  api: apiMock,
}));

vi.mock('./auth', () => ({
  buildAuthHeaders: (token: string) => buildAuthHeadersMock(token),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token-123',
}));

describe('drafts api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    apiMock.post.mockReset();
    apiMock.patch.mockReset();
    buildAuthHeadersMock.mockClear();
  });

  it('normalizes draft metadata from string payloads', async () => {
    apiMock.get.mockResolvedValue([
      {
        id: 'draft-1',
        user_email: 'user@example.com',
        image_storage_path: null,
        urls: null,
        ticket_url: null,
        location_hint: null,
        extra_context: null,
        status: 'ready',
        error_message: null,
        metadata: '{"poster_id":"poster-1"}',
        created_at: '',
        updated_at: '',
      },
    ]);

    const drafts = await fetchDrafts();

    expect(drafts[0].metadata).toEqual({ poster_id: 'poster-1' });
    expect(apiMock.get).toHaveBeenCalledWith('/drafts', {
      headers: { Authorization: 'Bearer token-123' },
    });
  });

  it('normalizes draft metadata on mutations', async () => {
    apiMock.post.mockResolvedValueOnce({
      id: 'draft-2',
      user_email: 'user@example.com',
      image_storage_path: null,
      urls: null,
      ticket_url: null,
      location_hint: null,
      extra_context: null,
      status: 'processing',
      error_message: null,
      metadata: '{"poster_id":"poster-2"}',
      created_at: '',
      updated_at: '',
    });
    apiMock.post.mockResolvedValueOnce({
      id: 'draft-4',
      user_email: 'user@example.com',
      image_storage_path: null,
      urls: null,
      ticket_url: null,
      location_hint: null,
      extra_context: null,
      status: 'processing',
      error_message: null,
      metadata: null,
      created_at: '',
      updated_at: '',
    });

    apiMock.patch.mockResolvedValue({
      id: 'draft-3',
      user_email: 'user@example.com',
      image_storage_path: null,
      urls: null,
      ticket_url: null,
      location_hint: null,
      extra_context: null,
      status: 'ready',
      error_message: null,
      metadata: '{"poster_id":"poster-3"}',
      created_at: '',
      updated_at: '',
    });

    const created = await createDraft({ status: 'processing' });
    const updated = await updateDraft('draft-3', { status: 'ready' });
    const retried = await retryDraft('draft-4');

    expect(created.metadata).toEqual({ poster_id: 'poster-2' });
    expect(updated.metadata).toEqual({ poster_id: 'poster-3' });
    expect(retried.metadata).toBeNull();
  });
});
