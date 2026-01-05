import { createRoot } from 'solid-js';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { useUploadModalState, parseUrlsFromBackend } from './useUploadModalState';

const fetchDraftsMock = vi.fn();
const fetchUserPostersMock = vi.fn();
const deleteUserPosterMock = vi.fn();
const deleteDraftMock = vi.fn();
const getDraftImageUrlMock = vi.fn();
const showErrorMock = vi.fn();
const showSuccessMock = vi.fn();
const markPosterDeletedMock = vi.fn();
const clearPosterDeletedMock = vi.fn();
const getDeletedPosterIdsMock = vi.fn();
const revokeObjectUrlMock = vi.fn();

let authValue = true;
let userValue: { id: string; email: string } | null = { id: 'user-1', email: 'user@example.com' };
let tokenValue: string | null = 'token-123';

vi.mock('@stores/auth', () => ({
  useAuth: () => ({
    isAuthenticated: () => authValue,
    user: () => userValue,
  }),
  getAccessToken: () => tokenValue,
}));

vi.mock('@stores/toast', () => ({
  showError: (msg: string) => showErrorMock(msg),
  showSuccess: (msg: string) => showSuccessMock(msg),
}));

vi.mock('@lib/api/drafts', () => ({
  fetchDrafts: () => fetchDraftsMock(),
  deleteDraft: (id: string) => deleteDraftMock(id),
  getDraftImageUrl: (id: string) => getDraftImageUrlMock(id),
}));

vi.mock('@lib/api/events', () => ({
  fetchUserPosters: (token: string) => fetchUserPostersMock(token),
  deleteUserPoster: (posterId: string, token: string) => deleteUserPosterMock(posterId, token),
}));

vi.mock('@lib/cache/optimisticActions', () => ({
  markPosterDeleted: (userKey: string, posterId: string) => markPosterDeletedMock(userKey, posterId),
  clearPosterDeleted: (userKey: string, posterId: string) => clearPosterDeletedMock(userKey, posterId),
  getDeletedPosterIds: (userKey: string) => getDeletedPosterIdsMock(userKey),
}));

vi.mock('@/hooks/useMobile', () => ({
  useMobile: () => () => false,
}));

vi.mock('@/utils/objectUrl', () => ({
  revokeObjectUrl: (url: string | null) => revokeObjectUrlMock(url),
}));

vi.mock('@/utils/event', () => ({
  createEventSummaryFallback: () => ({
    poster_id: 'poster-1',
    title: 'Event',
    poster_url: '/poster.jpg',
    schedule: null,
    event_datetime: null,
    event_datetimes: null,
    location: null,
    venue_name: null,
    venue_city: null,
    venue_maps_url: null,
    performers: null,
    overall_theme: null,
    atmosphere: null,
    atmosphere_tags: null,
    event_type: null,
    is_recurring: false,
    recurrence_pattern: null,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
  }),
  createEventSummaryFromUserPoster: () => ({
    poster_id: 'poster-2',
    title: 'Poster',
    poster_url: '/poster.jpg',
    schedule: null,
    event_datetime: null,
    event_datetimes: null,
    location: null,
    venue_name: null,
    venue_city: null,
    venue_maps_url: null,
    performers: null,
    overall_theme: null,
    atmosphere: null,
    atmosphere_tags: null,
    event_type: null,
    is_recurring: false,
    recurrence_pattern: null,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
  }),
  createEventSlug: () => 'poster',
  updateUrlHash: vi.fn(),
}));

vi.mock('@/utils/fileValidation', () => ({
  validateImageFile: () => null,
}));

describe('useUploadModalState', () => {
  beforeEach(() => {
    fetchDraftsMock.mockResolvedValue([]);
    fetchUserPostersMock.mockResolvedValue([]);
    deleteUserPosterMock.mockResolvedValue({ status: 'success' });
    deleteDraftMock.mockResolvedValue(undefined);
    getDraftImageUrlMock.mockResolvedValue('');
    showErrorMock.mockReset();
    showSuccessMock.mockReset();
    markPosterDeletedMock.mockReset();
    clearPosterDeletedMock.mockReset();
    getDeletedPosterIdsMock.mockReturnValue([]);
    revokeObjectUrlMock.mockReset();
    authValue = true;
    tokenValue = 'token-123';
    userValue = { id: 'user-1', email: 'user@example.com' };
  });

  it('transitions to crop step on file selection', () => {
    createRoot((dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const file = new File(['image'], 'poster.png', { type: 'image/png' });
      const input = document.createElement('input');
      Object.defineProperty(input, 'files', { value: [file] });

      state.handleFileInputChange({ target: input } as unknown as Event);

      expect(state.step()).toBe('crop');
      expect(state.state().file).toBe(file);

      dispose();
    });
  });

  it('handles deleting published posters with optimistic updates', async () => {
    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });

      await state.handleDeletePublished('poster-1');

      expect(markPosterDeletedMock).toHaveBeenCalledWith('user@example.com', 'poster-1');
      expect(deleteUserPosterMock).toHaveBeenCalledWith('poster-1', 'token-123');
      expect(clearPosterDeletedMock).toHaveBeenCalledWith('user@example.com', 'poster-1');
      expect(showSuccessMock).toHaveBeenCalled();

      dispose();
    });
  });

  it('resets state on close', () => {
    createRoot((dispose) => {
      const onOpenChange = vi.fn();
      const state = useUploadModalState({ open: true, onOpenChange });

      state.handleUpdate({ ticketUrl: 'https://tickets.example' });
      expect(state.state().ticketUrl).toBe('https://tickets.example');

      state.handleClose();

      expect(state.state().ticketUrl).toBe('');
      expect(state.step()).toBe('upload');
      expect(state.viewMode()).toBe('empty');
      expect(onOpenChange).toHaveBeenCalledWith(false);

      dispose();
    });
  });
});

describe('parseUrlsFromBackend', () => {
  it('returns empty array for null/undefined', () => {
    expect(parseUrlsFromBackend(null)).toEqual([]);
    expect(parseUrlsFromBackend(undefined)).toEqual([]);
  });

  it('returns empty array for empty string', () => {
    expect(parseUrlsFromBackend('')).toEqual([]);
    expect(parseUrlsFromBackend('  ')).toEqual([]);
  });

  it('returns empty array for "[]" string (fixes character iteration bug)', () => {
    expect(parseUrlsFromBackend('[]')).toEqual([]);
    expect(parseUrlsFromBackend(' [] ')).toEqual([]);
  });

  it('parses valid JSON array string', () => {
    expect(parseUrlsFromBackend('["https://example.com"]')).toEqual(['https://example.com']);
    expect(parseUrlsFromBackend('["url1", "url2"]')).toEqual(['url1', 'url2']);
  });

  it('filters empty strings from JSON array', () => {
    expect(parseUrlsFromBackend('["url1", "", "url2"]')).toEqual(['url1', 'url2']);
    expect(parseUrlsFromBackend('["", "  "]')).toEqual([]);
  });

  it('handles actual array input', () => {
    expect(parseUrlsFromBackend(['url1', 'url2'])).toEqual(['url1', 'url2']);
    expect(parseUrlsFromBackend([])).toEqual([]);
  });

  it('filters non-string and empty values from array', () => {
    expect(parseUrlsFromBackend(['url1', null, '', 'url2'])).toEqual(['url1', 'url2']);
    expect(parseUrlsFromBackend(['  ', ''])).toEqual([]);
  });

  it('treats single URL string as array with one element', () => {
    expect(parseUrlsFromBackend('https://example.com')).toEqual(['https://example.com']);
  });

  it('returns empty array for malformed JSON starting with [', () => {
    expect(parseUrlsFromBackend('[invalid')).toEqual([]);
    expect(parseUrlsFromBackend('[url1, url2]')).toEqual([]);
  });
});
