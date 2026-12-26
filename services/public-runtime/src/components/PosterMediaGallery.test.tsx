import { fireEvent, render, screen } from '@solidjs/testing-library';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PosterMedia } from '@localpulse/api-contracts';
import PosterMediaGallery from './PosterMediaGallery';

const mockBuildPosterGridSources = vi.hoisted(() =>
  vi.fn((src: string, _options?: unknown) => ({ src, srcSet: '', sizes: '' }))
);
const mockPosterDerivativesEnabled = vi.hoisted(() => vi.fn(() => false));

vi.mock('@/utils/imageSources', () => ({
  buildPosterGridSources: (src: string, options?: unknown) => mockBuildPosterGridSources(src, options),
  posterDerivativesEnabled: () => mockPosterDerivativesEnabled(),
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
    mockBuildPosterGridSources.mockClear();
    mockPosterDerivativesEnabled.mockReset();
    mockPosterDerivativesEnabled.mockReturnValue(false);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('preserves global sort_order in detail mode', () => {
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
    unmount();
  });

  it('prioritizes primary media on compact card surfaces', () => {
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

    const { container } = render(() => (
      <PosterMediaGallery
        media={media}
        fallbackUrl="/fallback.jpg"
        title="Poster"
        surface="card"
      />
    ));

    const items = container.querySelectorAll('.poster-media-item');
    expect(items).toHaveLength(2);
    expect(items[0].querySelector('img')?.getAttribute('alt')).toBe('Poster');
    expect(items[1].querySelector('img')?.getAttribute('alt')).toBe('Poster video preview');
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

  it('keeps compact card videos on the preview image before interaction', () => {
    mockShouldPrefetch.mockReturnValue(true);
    vi.useFakeTimers();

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
    ];

    const { container } = render(() => (
      <PosterMediaGallery
        media={media}
        fallbackUrl="/fallback.jpg"
        title="Poster"
        surface="card"
      />
    ));

    vi.advanceTimersByTime(5000);
    expect(container.querySelector('video')).toBeNull();
    expect(screen.getByRole('img', { name: 'Poster video preview' })).toBeInTheDocument();
  });

  // Regression: card-surface gallery must upgrade the active slide to a
  // real <video> after the user swipes/navigates. Before the fix,
  // `useVideoPrefetch` forced `shouldLoadVideo=false` for `surface="card"`
  // with no path to flip true, so card videos were stuck on the preview.
  it('upgrades the card-surface active slide to <video> after the user navigates', () => {
    mockShouldPrefetch.mockReturnValue(true);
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
    const originalScrollTo = HTMLElement.prototype.scrollTo;
    Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
      value: vi.fn(),
      configurable: true,
      writable: true,
    });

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
        media_url: '/video-1.mp4',
        preview_url: '/video-1.jpg',
      },
      {
        id: 'video-2',
        poster_id: 'poster-1',
        media_type: 'video',
        storage_path: null,
        preview_path: null,
        sort_order: 1,
        is_primary: false,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/video-2.mp4',
        preview_url: '/video-2.jpg',
      },
    ];

    const { container } = render(() => (
      <PosterMediaGallery
        media={media}
        fallbackUrl="/fallback.jpg"
        title="Poster"
        surface="card"
        showNavigation
      />
    ));

    expect(container.querySelector('video')).toBeNull();

    const nextBtn = screen.getByRole('button', { name: 'Next media' });
    fireEvent.click(nextBtn);

    expect(container.querySelector('video')).not.toBeNull();

    if (originalScrollTo) {
      HTMLElement.prototype.scrollTo = originalScrollTo;
    } else {
      delete (HTMLElement.prototype as { scrollTo?: typeof HTMLElement.prototype.scrollTo }).scrollTo;
    }
    if (originalMatchMedia) {
      window.matchMedia = originalMatchMedia;
    } else {
      delete (window as { matchMedia?: typeof window.matchMedia }).matchMedia;
    }
  });

  it('still upgrades videos in detail mode after the prefetch delay', async () => {
    mockShouldPrefetch.mockReturnValue(true);
    vi.useFakeTimers();
    const originalMatchMedia = window.matchMedia;
    const originalRequestIdleCallback = window.requestIdleCallback;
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
    delete (window as { requestIdleCallback?: typeof window.requestIdleCallback }).requestIdleCallback;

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
    ];

    const originalIntersectionObserver = globalThis.IntersectionObserver;
    delete (globalThis as { IntersectionObserver?: typeof IntersectionObserver }).IntersectionObserver;

    const { container } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" />
    ));

    await vi.advanceTimersByTimeAsync(700);
    expect(container.querySelector('video')).toBeInTheDocument();

    if (originalIntersectionObserver) {
      globalThis.IntersectionObserver = originalIntersectionObserver;
    }
    if (originalRequestIdleCallback) {
      window.requestIdleCallback = originalRequestIdleCallback;
    } else {
      delete (window as { requestIdleCallback?: typeof window.requestIdleCallback }).requestIdleCallback;
    }
    if (originalMatchMedia) {
      window.matchMedia = originalMatchMedia;
    } else {
      delete (window as { matchMedia?: typeof window.matchMedia }).matchMedia;
    }
  });

  it('keeps detail-surface videos mounted after prefetch even when they are off-screen', async () => {
    mockShouldPrefetch.mockReturnValue(true);
    vi.useFakeTimers();
    const originalMatchMedia = window.matchMedia;
    const originalRequestIdleCallback = window.requestIdleCallback;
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
    delete (window as { requestIdleCallback?: typeof window.requestIdleCallback }).requestIdleCallback;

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
        media_url: '/video-1.mp4',
        preview_url: '/video-1.jpg',
      },
      {
        id: 'video-2',
        poster_id: 'poster-1',
        media_type: 'video',
        storage_path: null,
        preview_path: null,
        sort_order: 1,
        is_primary: false,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/video-2.mp4',
        preview_url: '/video-2.jpg',
      },
    ];

    const originalIntersectionObserver = globalThis.IntersectionObserver;
    delete (globalThis as { IntersectionObserver?: typeof IntersectionObserver }).IntersectionObserver;

    const { container } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" />
    ));

    await vi.advanceTimersByTimeAsync(700);
    expect(container.querySelectorAll('video')).toHaveLength(2);

    if (originalIntersectionObserver) {
      globalThis.IntersectionObserver = originalIntersectionObserver;
    }
    if (originalRequestIdleCallback) {
      window.requestIdleCallback = originalRequestIdleCallback;
    } else {
      delete (window as { requestIdleCallback?: typeof window.requestIdleCallback }).requestIdleCallback;
    }
    if (originalMatchMedia) {
      window.matchMedia = originalMatchMedia;
    } else {
      delete (window as { matchMedia?: typeof window.matchMedia }).matchMedia;
    }
  });

  it('does not request derivatives for primary media when derivatives are globally disabled', () => {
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
    ];

    render(() => (
      <PosterMediaGallery
        media={media}
        fallbackUrl="/fallback.jpg"
        title="Poster"
        surface="card"
      />
    ));

    expect(mockBuildPosterGridSources).toHaveBeenCalledWith('/image-1.jpg', {
      useDerivatives: false,
    });
  });

  it('loads the original media_url on detail surface even when derivatives are globally enabled', () => {
    mockPosterDerivativesEnabled.mockReturnValue(true);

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
        media_url: '/original-poster.jpg',
        preview_url: '/original-poster.jpg',
      },
    ];

    const { container } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" surface="detail" />
    ));

    const img = container.querySelector('.poster-media-item img') as HTMLImageElement | null;
    expect(img?.getAttribute('src')).toBe('/original-poster.jpg');
    expect(img?.hasAttribute('srcset')).toBe(false);
    expect(mockBuildPosterGridSources).not.toHaveBeenCalled();
  });

  it('falls back to the original src when the primary image errors on a derivative', () => {
    mockPosterDerivativesEnabled.mockReturnValue(true);
    mockBuildPosterGridSources.mockImplementation((src: string) => ({
      src: `__DERIV__${src}`,
      srcSet: `__SET__${src}`,
      sizes: '__SIZES__',
    }));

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
    ];

    const { container } = render(() => (
      <PosterMediaGallery media={media} fallbackUrl="/fallback.jpg" title="Poster" surface="card" />
    ));

    const img = container.querySelector('.poster-media-item img') as HTMLImageElement | null;
    expect(img).not.toBeNull();
    expect(img!.getAttribute('src')).toBe('__DERIV__/image-1.jpg');
    expect(img!.getAttribute('srcset')).toBe('__SET__/image-1.jpg');

    fireEvent.error(img!);

    const imgAfter = container.querySelector('.poster-media-item img') as HTMLImageElement | null;
    expect(imgAfter).not.toBeNull();
    expect(imgAfter!.getAttribute('src')).toBe('/image-1.jpg');
    expect(imgAfter!.hasAttribute('srcset')).toBe(false);
    expect(imgAfter!.hasAttribute('sizes')).toBe(false);
  });

  it('falls back to the original preview when the video-preview image errors', () => {
    mockPosterDerivativesEnabled.mockReturnValue(true);
    mockBuildPosterGridSources.mockImplementation((src: string) => ({
      src: `__DERIV__${src}`,
      srcSet: `__SET__${src}`,
      sizes: '__SIZES__',
    }));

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
        preview_url: '/video-preview.jpg',
      },
    ];

    const { container } = render(() => (
      <PosterMediaGallery
        media={media}
        fallbackUrl="/fallback.jpg"
        title="Poster"
        surface="card"
      />
    ));

    const img = container.querySelector('.poster-media-item img') as HTMLImageElement | null;
    expect(img).not.toBeNull();
    expect(img!.getAttribute('src')).toBe('__DERIV__/video-preview.jpg');

    fireEvent.error(img!);

    const imgAfter = container.querySelector('.poster-media-item img') as HTMLImageElement | null;
    expect(imgAfter).not.toBeNull();
    expect(imgAfter!.getAttribute('src')).toBe('/video-preview.jpg');
    expect(imgAfter!.hasAttribute('srcset')).toBe(false);
  });

  it('applies eager responsive loading hints to the first compact-card preview', () => {
    mockPosterDerivativesEnabled.mockReturnValue(true);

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
    ];

    render(() => (
      <PosterMediaGallery
        media={media}
        fallbackUrl="/fallback.jpg"
        title="Poster"
        surface="card"
        eagerFirstMedia
      />
    ));

    const img = screen.getByRole('img', { name: 'Poster video preview' });
    expect(img).toHaveAttribute('loading', 'eager');
    expect(img).toHaveAttribute('decoding', 'sync');
    expect(img).toHaveAttribute('fetchpriority', 'high');
    expect(mockBuildPosterGridSources).toHaveBeenCalledWith('/video.jpg', { useDerivatives: true });
  });

  // Regression: only the index-0 image should carry eager loading hints.
  // Before the reactivity fix, `attrs` was captured at mount time so
  // stale `eager()` values could leak to later slides.
  it('only tags the first image slide as eager when eagerFirstMedia is set', () => {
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

    const { container } = render(() => (
      <PosterMediaGallery
        media={media}
        fallbackUrl="/fallback.jpg"
        title="Poster"
        eagerFirstMedia
      />
    ));

    const imgs = container.querySelectorAll('.poster-media-item-image');
    expect(imgs).toHaveLength(2);
    expect(imgs[0].getAttribute('loading')).toBe('eager');
    expect(imgs[0].getAttribute('decoding')).toBe('sync');
    expect(imgs[0].getAttribute('fetchpriority')).toBe('high');
    expect(imgs[1].getAttribute('loading')).toBe('lazy');
    expect(imgs[1].getAttribute('decoding')).toBe('async');
    expect(imgs[1].hasAttribute('fetchpriority')).toBe(false);
  });
});
