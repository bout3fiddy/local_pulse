import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api/client';
import type { Draft } from '@/lib/api/drafts';
import type { EventDetail } from '@/types/event';
import { useUploadModalState, parseUrlsFromBackend } from './useUploadModalState';
import type { UploadMediaItem } from './types';
import { resetMockToastStore, toastStoreMock } from '@/test-utils/mockToast';

const fetchDraftsMock = vi.fn();
const fetchUserPostersMock = vi.fn();
const deleteUserPosterMock = vi.fn();
const deleteDraftMock = vi.fn();
const getDraftImageUrlMock = vi.fn();
const createDraftMock = vi.fn();
const updateDraftMock = vi.fn();
const retryDraftMock = vi.fn();
const fetchDraftMediaMock = vi.fn();
const uploadDraftMediaMock = vi.fn();
const syncDraftMediaMock = vi.fn();
const deleteDraftMediaMock = vi.fn();
const uploadIngestionMediaMock = vi.fn();
const markPosterDeletedMock = vi.fn();
const clearPosterDeletedMock = vi.fn();
const getDeletedPosterIdsMock = vi.fn();
const revokeObjectUrlMock = vi.fn();
const openEventHashMock = vi.fn();
const closeEventHashMock = vi.fn();
const fetchEventDetailCachedMock = vi.fn();
const createEventSummaryFromDetailMock = vi.fn();
const dispatchPosterPublishedMock = vi.fn();
const dispatchPosterDeletedMock = vi.fn();
const invalidateEventDetailsByEntityMock = vi.fn();
const clearEventListCacheMock = vi.fn();
const showErrorMock = toastStoreMock.showError;
const showSuccessMock = toastStoreMock.showSuccess;
const showInfoMock = toastStoreMock.showInfo;

let authValue = true;
let userValue: { id: string; email: string } | null = { id: 'user-1', email: 'user@example.com' };
let tokenValue: string | null = 'token-123';
let isMobileValue = false;

const baseDraft: Draft = {
  id: 'draft-1',
  user_email: 'user@example.com',
  image_storage_path: null,
  urls: [],
  ticket_url: null,
  location_hint: null,
  extra_context: null,
  created_at: '',
  updated_at: '',
};

const buildDraft = (overrides: Partial<Draft> = {}): Draft => ({
  ...baseDraft,
  ...overrides,
});

type EventDetailOverrides = Omit<Partial<EventDetail>, 'poster' | 'event'> & {
  poster?: Partial<EventDetail['poster']>;
  event?: Partial<EventDetail['event']>;
};

const baseEventDetail: EventDetail = {
  poster: {
    poster_id: 'poster-1',
    file_path: 'posters/1.png',
    status: 'compiled',
    poster_text: null,
    overall_theme: null,
    visual_style: null,
    atmosphere: null,
    atmosphere_tags: null,
    target_audience: null,
    audience_tags: null,
    website_url: null,
    website_source: null,
    user_provided_urls: null,
    ticketing_url: null,
    vision_status: null,
    vision_completed_at: null,
    enriched_at: null,
    uploaded_by: null,
    compiled_pulse_script: 'script',
  },
  event: {
    event_id: 'event-1',
    title: 'Event',
    description: null,
    schedule: null,
    event_datetime: null,
    event_datetimes: null,
    location: null,
    performers: null,
    pricing: null,
    event_page_url: null,
    is_recurring: false,
    recurrence_pattern: null,
    is_cancelled: false,
    is_sold_out: false,
    is_postponed: false,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
    overall_theme: null,
    genres: null,
    moods: null,
  },
  performers: [],
  venue: null,
  poster_url: '/poster.jpg',
  poster_media: [],
};

const buildEventDetail = (overrides: EventDetailOverrides = {}): EventDetail => ({
  ...baseEventDetail,
  ...overrides,
  poster: { ...baseEventDetail.poster, ...(overrides.poster ?? {}) },
  event: { ...baseEventDetail.event, ...(overrides.event ?? {}) },
  performers: overrides.performers ?? baseEventDetail.performers,
  venue: overrides.venue ?? baseEventDetail.venue,
  poster_media: overrides.poster_media ?? baseEventDetail.poster_media,
});

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    isAuthenticated: () => authValue,
    user: () => userValue,
  }),
  getAccessToken: () => tokenValue,
}));

vi.mock('@/stores/toast', async () => (await import('@/test-utils/mockToast')).mockToastStore());

vi.mock('@/lib/api/drafts', () => ({
  fetchDrafts: () => fetchDraftsMock(),
  deleteDraft: (id: string) => deleteDraftMock(id),
  getDraftImageUrl: (id: string) => getDraftImageUrlMock(id),
  createDraft: (payload: unknown) => createDraftMock(payload),
  updateDraft: (id: string, payload: unknown) => updateDraftMock(id, payload),
  retryDraft: (id: string) => retryDraftMock(id),
  fetchDraftMedia: (id: string) => fetchDraftMediaMock(id),
  uploadDraftMedia: (id: string, file: Blob, options: unknown) =>
    uploadDraftMediaMock(id, file, options),
  syncDraftMedia: (id: string, payload: unknown) => syncDraftMediaMock(id, payload),
  deleteDraftMedia: (id: string, mediaId: string) => deleteDraftMediaMock(id, mediaId),
}));

vi.mock('@/lib/api/events', () => ({
  fetchUserPosters: (token: string) => fetchUserPostersMock(token),
  deleteUserPoster: (posterId: string, token: string) => deleteUserPosterMock(posterId, token),
}));

vi.mock('@/lib/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api')>();
  return {
    ...actual,
    uploadIngestionMedia: (...args: unknown[]) => uploadIngestionMediaMock(...args),
  };
});

vi.mock('@/lib/cache/optimisticActions', () => ({
  markPosterDeleted: (userKey: string, posterId: string) =>
    markPosterDeletedMock(userKey, posterId),
  clearPosterDeleted: (userKey: string, posterId: string) =>
    clearPosterDeletedMock(userKey, posterId),
  getDeletedPosterIds: (userKey: string) => getDeletedPosterIdsMock(userKey),
}));

vi.mock('@/hooks/useMobile', () => ({
  useMobile: () => () => isMobileValue,
}));

vi.mock('@/utils/objectUrl', () => ({
  revokeObjectUrl: (url: string | null) => revokeObjectUrlMock(url),
}));

vi.mock('@/utils/event', () => ({
  closeEventHash: () => closeEventHashMock(),
  createEventSummaryFallback: () => ({
    poster_id: 'poster-1',
    title: 'Event',
    poster_url: '/poster.jpg',
    poster_media: [],
    published: false,
    schedule: null,
    event_datetime: null,
    event_datetimes: null,
    location: null,
    venue_name: null,
    venue_city: null,
    venue_maps_url: null,
    performers: null,
    pricing: null,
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
  createEventSummaryFromDetail: (...args: unknown[]) => createEventSummaryFromDetailMock(...args),
  createEventSummaryFromUserPoster: () => ({
    poster_id: 'poster-2',
    title: 'Poster',
    poster_url: '/poster.jpg',
    poster_media: [],
    published: true,
    schedule: null,
    event_datetime: null,
    event_datetimes: null,
    location: null,
    venue_name: null,
    venue_city: null,
    venue_maps_url: null,
    performers: null,
    pricing: null,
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
  openEventHash: (...args: unknown[]) => openEventHashMock(...args),
}));

vi.mock('@/utils/fileValidation', () => ({
  getMediaType: () => 'image',
  validateMediaFile: () => null,
  validateMediaSelection: () => null,
  validateImageFile: () => null,
}));

vi.mock('@/utils/posterEvents', () => ({
  dispatchPosterPublished: (posterId: string) => dispatchPosterPublishedMock(posterId),
  dispatchPosterDeleted: (posterId: string) => dispatchPosterDeletedMock(posterId),
}));

vi.mock('@/lib/cache/eventDetails', () => ({
  fetchEventDetailCached: (...args: unknown[]) => fetchEventDetailCachedMock(...args),
  invalidateEventDetailsByEntity: (...args: unknown[]) => invalidateEventDetailsByEntityMock(...args),
}));

vi.mock('@/lib/cache/eventList', () => ({
  clearEventListCache: () => clearEventListCacheMock(),
}));

describe('useUploadModalState', () => {
  beforeEach(() => {
    fetchDraftsMock.mockResolvedValue([]);
    fetchUserPostersMock.mockResolvedValue([]);
    deleteUserPosterMock.mockResolvedValue({ status: 'success' });
    deleteDraftMock.mockResolvedValue(undefined);
    getDraftImageUrlMock.mockResolvedValue('');
    resetMockToastStore();
    createDraftMock.mockReset();
    updateDraftMock.mockReset();
    retryDraftMock.mockReset();
    fetchDraftMediaMock.mockReset();
    uploadDraftMediaMock.mockReset();
    syncDraftMediaMock.mockReset();
    deleteDraftMediaMock.mockReset();
    uploadIngestionMediaMock.mockReset();
    markPosterDeletedMock.mockReset();
    clearPosterDeletedMock.mockReset();
    getDeletedPosterIdsMock.mockReturnValue([]);
    revokeObjectUrlMock.mockReset();
    openEventHashMock.mockReset();
    closeEventHashMock.mockReset();
    fetchEventDetailCachedMock.mockReset();
    createEventSummaryFromDetailMock.mockReset();
    dispatchPosterPublishedMock.mockReset();
    fetchDraftMediaMock.mockResolvedValue([]);
    uploadDraftMediaMock.mockResolvedValue({
      id: 'media-1',
      draft_id: 'draft-1',
      media_type: 'image',
      storage_path: 'storage/path.jpg',
      preview_path: null,
      sort_order: 0,
      is_primary: true,
      media_url: null,
      preview_url: null,
    });
    syncDraftMediaMock.mockResolvedValue(undefined);
    deleteDraftMediaMock.mockResolvedValue(undefined);
    authValue = true;
    tokenValue = 'token-123';
    userValue = { id: 'user-1', email: 'user@example.com' };
    isMobileValue = false;
  });

  it('keeps upload step on file selection and advances on next', () => {
    createRoot((dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const file = new File(['image'], 'poster.png', { type: 'image/png' });
      const input = document.createElement('input');
      Object.defineProperty(input, 'files', { value: [file] });

      state.handleFileInputChange({ target: input } as unknown as Event);

      expect(state.step()).toBe('upload');
      expect(state.state().file).toBe(file);

      state.handleNext();
      expect(state.step()).toBe('crop');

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

  it('resets collapsed mobile sidebar on close and keeps sidebar visible on reopen', async () => {
    isMobileValue = true;

    await createRoot(async (dispose) => {
      const [open, setOpen] = createSignal(true);
      const state = useUploadModalState({
        get open() {
          return open();
        },
        onOpenChange: (nextOpen: boolean) => setOpen(nextOpen),
      });

      state.handleNewUpload();
      expect(state.sidebarCollapsed()).toBe(true);

      state.handleOpenChange(false);
      await Promise.resolve();

      setOpen(true);
      await Promise.resolve();

      expect(state.sidebarCollapsed()).toBe(false);
      expect(state.showSidebar()).toBe(true);
      expect(state.showContent()).toBe(false);

      state.setSidebarCollapsed(true);
      expect(state.showSidebar()).toBe(true);
      expect(state.showContent()).toBe(false);

      dispose();
    });
  });

  it('does not close event hash on initial mount when modal starts closed', async () => {
    await createRoot(async (dispose) => {
      useUploadModalState({ open: false, onOpenChange: vi.fn() });
      await Promise.resolve();

      expect(closeEventHashMock).not.toHaveBeenCalled();

      dispose();
    });
  });

  it('opens editor when selecting a ready draft', async () => {
    const readyDraft = buildDraft({
      id: 'draft-ready',
      image_storage_path: 'img/path',
      location_hint: 'Venue',
      status: 'ready',
      metadata: { poster_id: 'poster-123', poster_url: '/poster.jpg', event_title: 'Title' },
    });

    getDraftImageUrlMock.mockResolvedValue('https://example.com/poster.jpg');
    fetchEventDetailCachedMock.mockResolvedValue({
      poster: { poster_id: 'poster-123', compiled_pulse_script: 'script' },
      event: { title: 'Title' },
      performers: [],
      venue: null,
      poster_url: 'https://example.com/poster.jpg',
      poster_media: [],
    });
    createEventSummaryFromDetailMock.mockReturnValue({
      poster_id: 'poster-123',
      title: 'Title',
      poster_url: '/poster.jpg',
      poster_media: [],
      published: false,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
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
    });

    await createRoot(async (dispose) => {
      const onOpenChange = vi.fn();
      const state = useUploadModalState({ open: true, onOpenChange });
      await state.handleSelectDraft(readyDraft);
      expect(openEventHashMock).toHaveBeenCalled();
      expect(state.previewEvent()).not.toBeNull();
      expect(onOpenChange).toHaveBeenCalledWith(false);
      state.handleOpenChange(false);
      expect(state.previewEvent()).not.toBeNull();
      expect(onOpenChange).toHaveBeenCalledTimes(1);
      dispose();
    });
  });

  it('keeps draft view when ready draft is missing poster id', async () => {
    const readyDraft = buildDraft({
      id: 'draft-ready',
      image_storage_path: 'img/path',
      location_hint: 'Venue',
      status: 'ready',
      metadata: null,
    });

    getDraftImageUrlMock.mockResolvedValue('https://example.com/poster.jpg');

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      await state.handleSelectDraft(readyDraft);

      expect(showInfoMock).toHaveBeenCalledWith(
        'This draft is still processing. Please try again in a moment.'
      );
      expect(state.previewEvent()).toBeNull();
      expect(openEventHashMock).not.toHaveBeenCalled();

      dispose();
    });
  });

  it('keeps preview open when modal closes for ready draft', async () => {
    const readyDraft = buildDraft({
      id: 'draft-ready',
      image_storage_path: 'img/path',
      location_hint: 'Venue',
      status: 'ready',
      metadata: { poster_id: 'poster-123', poster_url: '/poster.jpg', event_title: 'Title' },
    });

    getDraftImageUrlMock.mockResolvedValue('https://example.com/poster.jpg');
    fetchEventDetailCachedMock.mockResolvedValue({
      poster: { poster_id: 'poster-123', compiled_pulse_script: 'script' },
      event: { title: 'Title' },
      performers: [],
      venue: null,
      poster_url: 'https://example.com/poster.jpg',
      poster_media: [],
    });
    createEventSummaryFromDetailMock.mockReturnValue({
      poster_id: 'poster-123',
      title: 'Title',
      poster_url: '/poster.jpg',
      poster_media: [],
      published: false,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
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
    });

    await createRoot(async (dispose) => {
      const [open, setOpen] = createSignal(true);
      const state = useUploadModalState({
        get open() {
          return open();
        },
        onOpenChange: (value: boolean) => setOpen(value),
      });

      await state.handleSelectDraft(readyDraft);
      expect(open()).toBe(false);
      expect(state.previewEvent()).not.toBeNull();

      dispose();
    });
  });

  it('closes preview hash once when modal is already closed', async () => {
    const readyDraft = buildDraft({
      id: 'draft-ready',
      image_storage_path: 'img/path',
      location_hint: 'Venue',
      status: 'ready',
      metadata: { poster_id: 'poster-123', poster_url: '/poster.jpg', event_title: 'Title' },
    });

    getDraftImageUrlMock.mockResolvedValue('https://example.com/poster.jpg');
    fetchEventDetailCachedMock.mockResolvedValue(
      buildEventDetail({
        poster: { poster_id: 'poster-123', compiled_pulse_script: 'script' },
        event: { title: 'Title' },
        poster_url: 'https://example.com/poster.jpg',
        poster_media: [],
      })
    );
    createEventSummaryFromDetailMock.mockReturnValue({
      poster_id: 'poster-123',
      title: 'Title',
      poster_url: '/poster.jpg',
      poster_media: [],
      published: false,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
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
    });

    await createRoot(async (dispose) => {
      const [open, setOpen] = createSignal(true);
      const state = useUploadModalState({
        get open() {
          return open();
        },
        onOpenChange: (value: boolean) => setOpen(value),
      });

      await state.handleSelectDraft(readyDraft);
      expect(open()).toBe(false);

      closeEventHashMock.mockClear();
      state.handlePreviewClose();
      await Promise.resolve();

      expect(closeEventHashMock).toHaveBeenCalledTimes(1);

      dispose();
    });
  });

  it('hides unpublished posters from published list', async () => {
    fetchUserPostersMock.mockResolvedValue([
      {
        poster_id: 'pub-1',
        poster_url: '/p1.jpg',
        title: 'Published',
        venue_name: null,
        venue_city: null,
        event_date: null,
        status: 'compiled',
        created_at: '',
        published: true,
      },
      {
        poster_id: 'draft-2',
        poster_url: '/p2.jpg',
        title: 'Unpublished',
        venue_name: null,
        venue_city: null,
        event_date: null,
        status: 'compiled',
        created_at: '',
        published: false,
      },
      {
        poster_id: 'draft-3',
        poster_url: '/p3.jpg',
        title: 'Unknown',
        venue_name: null,
        venue_city: null,
        event_date: null,
        status: 'compiled',
        created_at: '',
      },
    ]);

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();

      expect(state.visiblePublishedPosters().map((p) => p.poster_id)).toEqual(['pub-1']);
      dispose();
    });
  });

  it('dispatches published event when new poster appears while modal is open', async () => {
    fetchUserPostersMock
      .mockResolvedValueOnce([
        {
          poster_id: 'pub-1',
          poster_url: '/p1.jpg',
          title: 'Poster 1',
          venue_name: null,
          venue_city: null,
          event_date: null,
          status: 'compiled',
          published: true,
          created_at: '',
        },
      ])
      .mockResolvedValueOnce([
        {
          poster_id: 'pub-1',
          poster_url: '/p1.jpg',
          title: 'Poster 1',
          venue_name: null,
          venue_city: null,
          event_date: null,
          status: 'compiled',
          published: true,
          created_at: '',
        },
        {
          poster_id: 'pub-2',
          poster_url: '/p2.jpg',
          title: 'Poster 2',
          venue_name: null,
          venue_city: null,
          event_date: null,
          status: 'compiled',
          published: true,
          created_at: '',
        },
      ]);

    getDraftImageUrlMock.mockResolvedValue('blob:preview');
    fetchEventDetailCachedMock.mockResolvedValue(buildEventDetail());
    createEventSummaryFromDetailMock.mockReturnValue({
      poster_id: 'poster-1',
      title: 'Event',
      poster_url: '/poster.jpg',
      poster_media: [],
      published: false,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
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
    });

    const readyDraft = buildDraft({
      id: 'draft-1',
      image_storage_path: 'path',
      status: 'ready',
      metadata: { poster_id: 'poster-1' },
    });

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      await Promise.resolve();
      await Promise.resolve();

      await state.handleSelectDraft(readyDraft);
      await state.handlePublishSuccess('poster-1');
      await Promise.resolve();
      await Promise.resolve();
      await new Promise((resolve) => setTimeout(resolve, 0));
      await Promise.resolve();
      await Promise.resolve();

      expect(dispatchPosterPublishedMock).toHaveBeenCalledWith('pub-2');
      dispose();
    });
  });

  it('resets state when handleOpenChange closes', () => {
    createRoot((dispose) => {
      const onOpenChange = vi.fn();
      const state = useUploadModalState({ open: true, onOpenChange });

      state.handleUpdate({ ticketUrl: 'https://tickets.example', previewUrl: 'blob:preview' });
      state.handleOpenChange(false);

      expect(state.state().ticketUrl).toBe('');
      expect(state.viewMode()).toBe('empty');
      expect(revokeObjectUrlMock).toHaveBeenCalledWith('blob:preview');
      expect(onOpenChange).toHaveBeenCalledWith(false);

      dispose();
    });
  });

  it('handles navigation between flow steps', () => {
    createRoot((dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const file = new File(['image'], 'poster.png', { type: 'image/png' });
      const input = document.createElement('input');
      Object.defineProperty(input, 'files', { value: [file] });

      state.handleFileInputChange({ target: input } as unknown as Event);
      expect(state.step()).toBe('upload');

      state.handleNext();
      expect(state.step()).toBe('crop');

      state.handleNext();
      expect(state.step()).toBe('metadata');

      state.handleBack();
      expect(state.step()).toBe('crop');

      state.handleBack();
      expect(state.step()).toBe('upload');

      dispose();
    });
  });

  it('skips crop and edits image when preview exists', () => {
    createRoot((dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const file = new File(['image'], 'poster.png', { type: 'image/png' });
      const media: UploadMediaItem[] = [
        {
          id: 'media-1',
          file,
          previewUrl: 'blob:preview',
          storagePath: null,
          mediaType: 'image',
          sortOrder: 0,
          isPrimary: true,
          draftMediaId: null,
        },
      ];

      state.handleSkipCrop();
      expect(state.step()).toBe('metadata');

      state.handleUpdate({ media, primaryMediaId: 'media-1' });
      state.handleEditImage();
      expect(state.step()).toBe('crop');

      dispose();
    });
  });

  it('triggers file picker changes and new upload flow', () => {
    vi.useFakeTimers();
    createRoot((dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const input = document.createElement('input');
      input.click = vi.fn();

      state.registerFileInput(input);
      state.handleChangeImage();
      expect(input.click).toHaveBeenCalledTimes(0);

      state.handleNewUpload();
      expect(state.viewMode()).toBe('new');
      expect(state.sidebarCollapsed()).toBe(true);

      vi.runAllTimers();
      expect(input.click).toHaveBeenCalledTimes(1);

      dispose();
    });
    vi.useRealTimers();
  });

  it('returns to previous step when canceling change image flow', () => {
    createRoot((dispose) => {
      const onOpenChange = vi.fn();
      const state = useUploadModalState({ open: true, onOpenChange });
      const file = new File(['video'], 'poster.mp4', { type: 'video/mp4' });
      const media: UploadMediaItem[] = [
        {
          id: 'media-1',
          file,
          previewUrl: 'blob:preview',
          storagePath: null,
          mediaType: 'video',
          sortOrder: 0,
          isPrimary: true,
          draftMediaId: null,
        },
      ];

      state.handleUpdate({ media, primaryMediaId: 'media-1' });
      state.handleNext();
      expect(state.step()).toBe('metadata');

      state.handleEditImage();
      expect(state.step()).toBe('upload');

      state.handleUploadCancel();
      expect(state.step()).toBe('metadata');
      expect(onOpenChange).not.toHaveBeenCalledWith(false);

      dispose();
    });
  });

  it('handles delete and retry errors', async () => {
    deleteDraftMock.mockRejectedValueOnce(new Error('nope'));
    retryDraftMock.mockRejectedValueOnce(new Error('retry failed'));

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });

      await state.handleDeleteDraft('draft-1');
      expect(showErrorMock).toHaveBeenCalled();

      await state.handleRetryDraft('draft-1');
      expect(showErrorMock).toHaveBeenCalled();

      dispose();
    });
  });

  it('updates state on successful retry', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        blob: async () => new Blob(['image']),
      })
      .mockResolvedValueOnce({
        ok: true,
        text: async () => '',
        headers: new Headers({ 'content-type': 'text/plain' }),
      });
    vi.stubGlobal('fetch', fetchMock);

    getDraftImageUrlMock.mockResolvedValue('https://example.com/draft.jpg');
    retryDraftMock.mockResolvedValueOnce({
      id: 'draft-1',
      user_email: 'user@example.com',
      image_storage_path: 'storage/path.jpg',
      urls: [],
      ticket_url: null,
      location_hint: null,
      extra_context: null,
      status: 'processing',
      error_message: null,
      metadata: null,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    });

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      state.handleUpdate({ draftId: 'draft-1', draftStatus: 'failed', draftError: 'oops' });

      await state.handleRetryDraft('draft-1');
      await Promise.resolve();
      await Promise.resolve();
      await new Promise((resolve) => setTimeout(resolve, 0));

      expect(state.state().draftStatus).toBe('processing');
      expect(state.state().draftError).toBeNull();
      expect(showInfoMock).toHaveBeenCalledWith('Retrying draft processing');
      expect(fetchMock).toHaveBeenNthCalledWith(1, 'https://example.com/draft.jpg');
      expect(uploadIngestionMediaMock).toHaveBeenCalled();

      dispose();
    });

    vi.unstubAllGlobals();
  });

  it('selects and clears published previews', () => {
    createRoot((dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const poster = {
        poster_id: 'poster-9',
        poster_url: '/poster.jpg',
        title: 'Poster',
        venue_name: null,
        venue_city: null,
        event_date: null,
        status: 'compiled',
        created_at: '',
        published: true,
      };

      state.handleSelectPublished(poster);
      expect(state.previewEvent()?.poster_id).toBe('poster-2');
      expect(openEventHashMock).toHaveBeenCalledWith('poster', state.previewEvent());

      state.handlePreviewClose();
      expect(state.previewEvent()).toBeNull();
      expect(closeEventHashMock).toHaveBeenCalled();

      dispose();
    });
  });

  it('removes draft after publish success for ready previews', async () => {
    const readyDraft = buildDraft({
      id: 'draft-ready',
      image_storage_path: 'img/path',
      location_hint: 'Venue',
      status: 'ready',
      metadata: { poster_id: 'poster-123', poster_url: '/poster.jpg', event_title: 'Title' },
    });

    fetchEventDetailCachedMock.mockResolvedValue(
      buildEventDetail({
        poster: { poster_id: 'poster-123', compiled_pulse_script: 'script' },
        event: { title: 'Title' },
        poster_url: 'https://example.com/poster.jpg',
        poster_media: [],
      })
    );
    createEventSummaryFromDetailMock.mockReturnValue({
      poster_id: 'poster-123',
      title: 'Title',
      poster_url: '/poster.jpg',
      poster_media: [],
      published: false,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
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
    });

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      await state.handleSelectDraft(readyDraft);

      await state.handlePublishSuccess('poster-123');

      expect(deleteDraftMock).toHaveBeenCalledWith('draft-ready');
      dispose();
    });
  });

  it('reopens upload review flow when another ready draft remains after publish', async () => {
    const readyDraft = buildDraft({
      id: 'draft-ready',
      image_storage_path: 'img/path',
      location_hint: 'Venue',
      status: 'ready',
      metadata: { poster_id: 'poster-123', poster_url: '/poster.jpg', event_title: 'Title' },
    });
    const nextReadyDraft = buildDraft({
      id: 'draft-next',
      status: 'ready',
    });

    fetchDraftsMock.mockResolvedValueOnce([]).mockResolvedValueOnce([readyDraft, nextReadyDraft]);
    fetchEventDetailCachedMock.mockResolvedValue(
      buildEventDetail({
        poster: { poster_id: 'poster-123', compiled_pulse_script: 'script' },
        event: { title: 'Title' },
        poster_url: 'https://example.com/poster.jpg',
        poster_media: [],
      })
    );
    createEventSummaryFromDetailMock.mockReturnValue({
      poster_id: 'poster-123',
      title: 'Title',
      poster_url: '/poster.jpg',
      poster_media: [],
      published: false,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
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
    });

    await createRoot(async (dispose) => {
      const [open, setOpen] = createSignal(true);
      const onRequestReviewDraft = vi.fn();
      const state = useUploadModalState({
        get open() {
          return open();
        },
        onOpenChange: (value: boolean) => setOpen(value),
        onRequestReviewDraft,
      });

      await state.handleSelectDraft(readyDraft);
      await state.handlePublishSuccess('poster-123');

      state.handlePreviewClose();

      expect(onRequestReviewDraft).toHaveBeenCalledWith('draft-next');
      expect(state.previewEvent()).toBeNull();
      dispose();
    });
  });

  it('falls back to home when no ready drafts remain after publish', async () => {
    const readyDraft = buildDraft({
      id: 'draft-ready',
      image_storage_path: 'img/path',
      location_hint: 'Venue',
      status: 'ready',
      metadata: { poster_id: 'poster-123', poster_url: '/poster.jpg', event_title: 'Title' },
    });
    const nonReviewableDraft = buildDraft({
      id: 'draft-processing',
      status: 'processing',
    });

    fetchDraftsMock.mockResolvedValueOnce([]).mockResolvedValueOnce([nonReviewableDraft]);
    fetchEventDetailCachedMock.mockResolvedValue(
      buildEventDetail({
        poster: { poster_id: 'poster-123', compiled_pulse_script: 'script' },
        event: { title: 'Title' },
        poster_url: 'https://example.com/poster.jpg',
        poster_media: [],
      })
    );
    createEventSummaryFromDetailMock.mockReturnValue({
      poster_id: 'poster-123',
      title: 'Title',
      poster_url: '/poster.jpg',
      poster_media: [],
      published: false,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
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
    });

    await createRoot(async (dispose) => {
      const [open, setOpen] = createSignal(true);
      const onRequestReviewDraft = vi.fn();
      const state = useUploadModalState({
        get open() {
          return open();
        },
        onOpenChange: (value: boolean) => setOpen(value),
        onRequestReviewDraft,
      });

      await state.handleSelectDraft(readyDraft);
      await state.handlePublishSuccess('poster-123');

      state.handlePreviewClose();

      expect(onRequestReviewDraft).not.toHaveBeenCalled();
      expect(state.previewEvent()).toBeNull();
      dispose();
    });
  });

  it('falls back to home and reports error when remaining draft lookup fails', async () => {
    const readyDraft = buildDraft({
      id: 'draft-ready',
      image_storage_path: 'img/path',
      location_hint: 'Venue',
      status: 'ready',
      metadata: { poster_id: 'poster-123', poster_url: '/poster.jpg', event_title: 'Title' },
    });

    fetchDraftsMock
      .mockResolvedValueOnce([])
      .mockRejectedValueOnce(new Error('draft fetch failed'));
    fetchEventDetailCachedMock.mockResolvedValue(
      buildEventDetail({
        poster: { poster_id: 'poster-123', compiled_pulse_script: 'script' },
        event: { title: 'Title' },
        poster_url: 'https://example.com/poster.jpg',
        poster_media: [],
      })
    );
    createEventSummaryFromDetailMock.mockReturnValue({
      poster_id: 'poster-123',
      title: 'Title',
      poster_url: '/poster.jpg',
      poster_media: [],
      published: false,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      location: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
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
    });

    await createRoot(async (dispose) => {
      const [open, setOpen] = createSignal(true);
      const onRequestReviewDraft = vi.fn();
      const state = useUploadModalState({
        get open() {
          return open();
        },
        onOpenChange: (value: boolean) => setOpen(value),
        onRequestReviewDraft,
      });

      await state.handleSelectDraft(readyDraft);
      await state.handlePublishSuccess('poster-123');
      state.handlePreviewClose();

      expect(onRequestReviewDraft).not.toHaveBeenCalled();
      expect(showErrorMock).toHaveBeenCalledWith('Unable to load remaining drafts. Returning to home.');
      dispose();
    });
  });

  it('sets preview event when viewing a poster', () => {
    createRoot((dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      state.handleUpdate({ posterId: 'poster-1', previewUrl: '/poster.jpg' });

      state.handleViewPoster();

      expect(state.previewEvent()).not.toBeNull();
      dispose();
    });
  });

  it('handles processing when unauthenticated', async () => {
    tokenValue = null;

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      await state.handleProcess();
      expect(showErrorMock).toHaveBeenCalledWith('Please sign in to upload posters');
      dispose();
    });
  });

  it('keeps uploaded draft media ids when a later upload fails', async () => {
    uploadDraftMediaMock
      .mockResolvedValueOnce({
        id: 'draft-media-1',
        draft_id: 'draft-1',
        media_type: 'image',
        storage_path: 'storage/one.jpg',
        preview_path: null,
        sort_order: 0,
        is_primary: true,
        media_url: null,
        preview_url: null,
      })
      .mockRejectedValueOnce(new Error('upload failed'));

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const file1 = new File(['image'], 'poster-1.png', { type: 'image/png' });
      const file2 = new File(['image'], 'poster-2.png', { type: 'image/png' });
      const media: UploadMediaItem[] = [
        {
          id: 'item-1',
          file: file1,
          previewUrl: 'blob:one',
          storagePath: null,
          mediaType: 'image',
          sortOrder: 0,
          isPrimary: true,
          draftMediaId: null,
        },
        {
          id: 'item-2',
          file: file2,
          previewUrl: 'blob:two',
          storagePath: null,
          mediaType: 'image',
          sortOrder: 1,
          isPrimary: false,
          draftMediaId: null,
        },
      ];

      state.handleUpdate({ draftId: 'draft-1', primaryMediaId: 'item-1', media });

      await expect(state.handlePersistDraftMedia('draft-1')).rejects.toThrow('upload failed');

      const updated = state.state().media.find((item) => item.id === 'item-1');
      const pending = state.state().media.find((item) => item.id === 'item-2');

      expect(updated?.draftMediaId).toBe('draft-media-1');
      expect(pending?.draftMediaId).toBeNull();
      expect(syncDraftMediaMock).not.toHaveBeenCalled();

      dispose();
    });
  });

  it('promotes a sync primary when legacy media has no draft id', async () => {
    uploadDraftMediaMock.mockResolvedValueOnce({
      id: 'draft-media-1',
      draft_id: 'draft-1',
      media_type: 'image',
      storage_path: 'storage/new.jpg',
      preview_path: null,
      sort_order: 1,
      is_primary: false,
      media_url: null,
      preview_url: null,
    });

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const file = new File(['image'], 'poster.png', { type: 'image/png' });
      const legacyItem: UploadMediaItem = {
        id: 'legacy-1',
        file: null,
        previewUrl: 'legacy',
        storagePath: 'storage/legacy.jpg',
        mediaType: 'image',
        sortOrder: 0,
        isPrimary: true,
        draftMediaId: null,
      };
      const newItem: UploadMediaItem = {
        id: 'new-1',
        file,
        previewUrl: 'blob:new',
        storagePath: null,
        mediaType: 'image',
        sortOrder: 1,
        isPrimary: false,
        draftMediaId: null,
      };

      state.handleUpdate({
        draftId: 'draft-1',
        primaryMediaId: legacyItem.id,
        imageStoragePath: legacyItem.storagePath,
        media: [legacyItem, newItem],
      });

      await state.handlePersistDraftMedia('draft-1');

      expect(syncDraftMediaMock).toHaveBeenCalledWith('draft-1', [
        { id: 'draft-media-1', sort_order: 1, is_primary: true },
      ]);
      expect(state.state().primaryMediaId).toBe('new-1');

      dispose();
    });
  });

  it('starts processing and background upload on success', async () => {
    createDraftMock.mockResolvedValue({ id: 'draft-1' });
    uploadIngestionMediaMock.mockResolvedValue({ poster_id: 'poster-1' });
    uploadDraftMediaMock.mockResolvedValue({
      id: 'draft-media-1',
      draft_id: 'draft-1',
      media_type: 'image',
      storage_path: 'storage/one.jpg',
      preview_path: null,
      sort_order: 0,
      is_primary: true,
      media_url: null,
      preview_url: null,
    });

    await createRoot(async (dispose) => {
      const onOpenChange = vi.fn();
      const state = useUploadModalState({ open: true, onOpenChange });
      const file = new File(['image'], 'poster.png', { type: 'image/png' });
      const input = document.createElement('input');
      Object.defineProperty(input, 'files', { value: [file] });
      state.handleFileInputChange({ target: input } as unknown as Event);

      await state.handleProcess();
      await Promise.resolve();
      await Promise.resolve();
      await new Promise((resolve) => setTimeout(resolve, 0));

      expect(uploadDraftMediaMock).toHaveBeenCalled();
      expect(syncDraftMediaMock).toHaveBeenCalled();
      expect(createDraftMock).toHaveBeenCalled();
      expect(uploadIngestionMediaMock).toHaveBeenCalled();
      expect(showInfoMock).toHaveBeenCalled();
      expect(onOpenChange).toHaveBeenCalledWith(false);

      dispose();
    });
  });

  it('does not mark drafts failed on upload timeouts', async () => {
    createDraftMock.mockResolvedValue({ id: 'draft-1' });
    uploadIngestionMediaMock.mockRejectedValueOnce(new ApiError('Request timeout', 408));
    uploadDraftMediaMock.mockResolvedValue({
      id: 'draft-media-1',
      draft_id: 'draft-1',
      media_type: 'image',
      storage_path: 'storage/one.jpg',
      preview_path: null,
      sort_order: 0,
      is_primary: true,
      media_url: null,
      preview_url: null,
    });

    await createRoot(async (dispose) => {
      const state = useUploadModalState({ open: true, onOpenChange: vi.fn() });
      const file = new File(['image'], 'poster.png', { type: 'image/png' });
      const input = document.createElement('input');
      Object.defineProperty(input, 'files', { value: [file] });
      state.handleFileInputChange({ target: input } as unknown as Event);

      await state.handleProcess();
      await Promise.resolve();
      await Promise.resolve();
      await new Promise((resolve) => setTimeout(resolve, 0));

      expect(updateDraftMock).not.toHaveBeenCalledWith(
        'draft-1',
        expect.objectContaining({ status: 'failed' })
      );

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
