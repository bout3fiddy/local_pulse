import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import type { EventSummary } from '@localpulse/api-contracts';
import { shareEventLink } from './share';
import { resetMockToastStore, toastStoreMock } from '@/test-utils/mockToast';

const SHARE_COPY_SUCCESS_MESSAGE = 'Link copied to clipboard';
const SHARE_UNAVAILABLE_MESSAGE = 'Sharing is not available on this device.';
const SHARE_FAILED_MESSAGE = 'Unable to share this event right now.';

const mockShowSuccess = toastStoreMock.showSuccess;
const mockShowError = toastStoreMock.showError;

vi.mock('@/utils/event', () => ({
  createEventSlug: () => 'test-event',
  buildEventShareUrl: () => 'https://localpulse.app/events/city/e/test-event--poster-1/',
}));

vi.mock('@/lib/toast/runtime', async () => (await import('@/test-utils/mockToast')).mockToastStore());

const event: EventSummary = {
  poster_id: 'poster-1',
  title: 'Test Event',
  schedule: null,
  event_datetime: '2026-01-10T20:00:00Z',
  event_datetimes: null,
  runs: null,
  start_time_unknown: false,
  venue_name: 'Venue',
  venue_city: 'City',
  venue_maps_url: null,
  performers: [],
  pricing: null,
  tags: null,
  event_type: 'concert',
  poster_url: 'https://example.com/poster.jpg',
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,  embed_urls: [],
  ticketing_url: null,

  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

describe('shareEventLink', () => {
  const originalShare = navigator.share;
  const originalClipboard = navigator.clipboard;
  const originalLocation = window.location;

  beforeEach(() => {
    resetMockToastStore();

    Object.defineProperty(window, 'location', {
      value: {
        ...originalLocation,
        origin: 'https://localpulse.app',
      },
      writable: true,
      configurable: true,
    });
  });

  afterEach(() => {
    Object.defineProperty(navigator, 'share', {
      value: originalShare,
      writable: true,
    });
    Object.defineProperty(navigator, 'clipboard', {
      value: originalClipboard,
      writable: true,
    });
    Object.defineProperty(window, 'location', {
      value: originalLocation,
      writable: true,
      configurable: true,
    });
  });

  it('uses the native share API when available', async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'share', { value: share, writable: true });

    await shareEventLink(event);

    expect(share).toHaveBeenCalledWith({
      title: event.title,
      url: 'https://localpulse.app/events/city/e/test-event--poster-1/',
    });
  });

  it('ignores abort errors from share', async () => {
    const share = vi.fn().mockRejectedValue(new DOMException('abort', 'AbortError'));
    Object.defineProperty(navigator, 'share', { value: share, writable: true });

    await shareEventLink(event);

    expect(mockShowError).not.toHaveBeenCalled();
  });

  it('shows error when share fails', async () => {
    const share = vi.fn().mockRejectedValue(new Error('boom'));
    Object.defineProperty(navigator, 'share', { value: share, writable: true });

    await shareEventLink(event);

    expect(mockShowError).toHaveBeenCalledWith(SHARE_FAILED_MESSAGE);
  });

  it('copies link when clipboard is available', async () => {
    Object.defineProperty(navigator, 'share', { value: undefined, writable: true });
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
      writable: true,
    });

    await shareEventLink(event);

    expect(navigator.clipboard.writeText).toHaveBeenCalled();
    expect(mockShowSuccess).toHaveBeenCalledWith(SHARE_COPY_SUCCESS_MESSAGE);
  });

  it('shows error when clipboard copy fails', async () => {
    Object.defineProperty(navigator, 'share', { value: undefined, writable: true });
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockRejectedValue(new Error('boom')) },
      writable: true,
    });

    await shareEventLink(event);

    expect(mockShowError).toHaveBeenCalledWith(SHARE_FAILED_MESSAGE);
  });

  it('shows error when no share mechanism exists', async () => {
    Object.defineProperty(navigator, 'share', { value: undefined, writable: true });
    Object.defineProperty(navigator, 'clipboard', { value: undefined, writable: true });

    await shareEventLink(event);

    expect(mockShowError).toHaveBeenCalledWith(SHARE_UNAVAILABLE_MESSAGE);
  });
});
