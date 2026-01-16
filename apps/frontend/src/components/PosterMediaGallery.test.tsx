import { render } from '@solidjs/testing-library';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PosterMedia } from '@/types/event';
import PosterMediaGallery from './PosterMediaGallery';

vi.mock('@/utils/imageSources', () => ({
  buildPosterGridSources: (src: string) => ({ src, srcSet: '', sizes: '' }),
}));

const mockGetNavigatorConnection = vi.fn(() => null);
const mockShouldPrefetch = vi.fn((connection: unknown) => {
  void connection;
  return false;
});

vi.mock('@/lib/prefetch/network', () => ({
  getNavigatorConnection: () => mockGetNavigatorConnection(),
  shouldPrefetch: (connection: unknown) => mockShouldPrefetch(connection),
}));

describe('PosterMediaGallery', () => {
  beforeEach(() => {
    mockGetNavigatorConnection.mockReset();
    mockGetNavigatorConnection.mockReturnValue(null);
    mockShouldPrefetch.mockReset();
    mockShouldPrefetch.mockReturnValue(false);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('orders media by global sort_order', () => {
    const media: PosterMedia[] = [
      {
        id: 'video-1',
        poster_id: 'poster-1',
        media_type: 'video',
        storage_path: null,
        preview_path: null,
        sort_order: 0,
        is_primary: false,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/video.mp4',
        preview_url: '/video.jpg',
      },
      {
        id: 'image-1',
        poster_id: 'poster-1',
        media_type: 'image',
        storage_path: null,
        preview_path: null,
        sort_order: 1,
        is_primary: true,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/image.jpg',
        preview_url: '/image.jpg',
      },
    ];

    const { container, unmount } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" />
    ));

    const items = container.querySelectorAll('.poster-media-item');
    expect(items).toHaveLength(2);
    expect(items[0].querySelector('img')?.getAttribute('alt')).toBe('Poster video preview');
    expect(items[1].querySelector('img')?.getAttribute('alt')).toBe('Poster');
  });

  it('clears prefetch timeout on cleanup', () => {
    mockShouldPrefetch.mockReturnValue(true);
    vi.useFakeTimers();
    const clearTimeoutSpy = vi.spyOn(globalThis, 'clearTimeout');
    const originalMatchMedia = window.matchMedia;
    window.matchMedia = vi.fn().mockReturnValue({
      matches: false,
      media: '',
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    });

    const media: PosterMedia[] = [
      {
        id: 'video-2',
        poster_id: 'poster-2',
        media_type: 'video',
        storage_path: null,
        preview_path: null,
        sort_order: 0,
        is_primary: false,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/video.mp4',
        preview_url: '/video.jpg',
      },
    ];

    const originalIntersectionObserver = globalThis.IntersectionObserver;
    delete (globalThis as { IntersectionObserver?: typeof IntersectionObserver }).IntersectionObserver;

    const { unmount } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" />
    ));

    unmount();

    expect(clearTimeoutSpy).toHaveBeenCalled();

    if (originalIntersectionObserver) {
      globalThis.IntersectionObserver = originalIntersectionObserver;
    }
    if (originalMatchMedia) {
      window.matchMedia = originalMatchMedia;
    } else {
      delete (window as { matchMedia?: typeof window.matchMedia }).matchMedia;
    }
  });

  it('auto-scrolls when media is images only', () => {
    vi.useFakeTimers();
    const originalScrollTo = HTMLElement.prototype.scrollTo;
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      value: vi.fn(),
      configurable: true,
      writable: true,
    });
    const scrollToSpy = vi.spyOn(HTMLElement.prototype, 'scrollTo');

    const media: PosterMedia[] = [
      {
        id: 'image-1',
        poster_id: 'poster-1',
        media_type: 'image',
        storage_path: null,
        preview_path: null,
        sort_order: 0,
        is_primary: true,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/image-1.jpg',
        preview_url: '/image-1.jpg',
      },
      {
        id: 'image-2',
        poster_id: 'poster-1',
        media_type: 'image',
        storage_path: null,
        preview_path: null,
        sort_order: 1,
        is_primary: false,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/image-2.jpg',
        preview_url: '/image-2.jpg',
      },
    ];

    const { container, unmount } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" />
    ));

    const track = container.querySelector('.poster-media-track');
    if (track) {
      Object.defineProperty(track, 'clientWidth', { value: 320, configurable: true });
    }

    vi.advanceTimersByTime(4100);
    expect(scrollToSpy).toHaveBeenCalled();
    unmount();
    scrollToSpy.mockRestore();
    if (originalScrollTo) {
      HTMLElement.prototype.scrollTo = originalScrollTo;
    } else {
      delete (HTMLElement.prototype as { scrollTo?: typeof HTMLElement.prototype.scrollTo }).scrollTo;
    }
  });

  it('does not auto-scroll when video is present', () => {
    vi.useFakeTimers();
    const originalScrollTo = HTMLElement.prototype.scrollTo;
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      value: vi.fn(),
      configurable: true,
      writable: true,
    });
    const scrollToSpy = vi.spyOn(HTMLElement.prototype, 'scrollTo');

    const media: PosterMedia[] = [
      {
        id: 'video-1',
        poster_id: 'poster-1',
        media_type: 'video',
        storage_path: null,
        preview_path: null,
        sort_order: 0,
        is_primary: true,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/video.mp4',
        preview_url: '/video.jpg',
      },
      {
        id: 'image-1',
        poster_id: 'poster-1',
        media_type: 'image',
        storage_path: null,
        preview_path: null,
        sort_order: 1,
        is_primary: false,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/image-1.jpg',
        preview_url: '/image-1.jpg',
      },
    ];

    const { unmount } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" />
    ));

    vi.advanceTimersByTime(4100);
    expect(scrollToSpy).not.toHaveBeenCalled();
    unmount();
    scrollToSpy.mockRestore();
    if (originalScrollTo) {
      HTMLElement.prototype.scrollTo = originalScrollTo;
    } else {
      delete (HTMLElement.prototype as { scrollTo?: typeof HTMLElement.prototype.scrollTo }).scrollTo;
    }
  });
});
