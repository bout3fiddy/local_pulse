import { For, Show, createEffect, createMemo, createSignal, on, onCleanup, onMount } from 'solid-js';
import type { PosterMedia } from '@localpulse/api-contracts';
import { buildPosterGridSources, posterDerivativesEnabled, type PosterImageSources } from '@/utils/imageSources';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';
import {
  calculateNextPosterMediaIndex,
  calculatePosterMediaActiveIndex,
  clearIntervalTimer,
  clearTimeoutTimer,
} from './posterMediaGalleryUtils';

interface PosterMediaGalleryProps {
  media: PosterMedia[] | null | undefined;
  fallbackUrl: string;
  title: string;
  showNavigation?: boolean;
  surface?: 'card' | 'detail';
  eagerFirstMedia?: boolean;
  onImageClick?: (src: string) => void;
}

const PREFETCH_ROOT_MARGIN = '240px';
const PREFETCH_IDLE_TIMEOUT_MS = 2000;
const PREFETCH_FALLBACK_DELAY_MS = 600;
const SCROLL_DEBOUNCE_MS = 40;
const AUTO_SCROLL_INTERVAL_MS = 4000;
const AUTO_SCROLL_RESET_DELAY_MS = 250;

function sortMediaByOrder(media: PosterMedia[]): PosterMedia[] {
  return [...media].sort((a, b) => {
    const order = a.sort_order - b.sort_order;
    if (order !== 0) return order;
    return a.id.localeCompare(b.id);
  });
}

function prioritizePrimaryMedia(media: PosterMedia[]): PosterMedia[] {
  const primaryIndex = media.findIndex((item) => item.is_primary);
  if (primaryIndex <= 0) return media;

  const next = [...media];
  const [primary] = next.splice(primaryIndex, 1);
  next.unshift(primary);
  return next;
}

function PosterMediaGallery(props: PosterMediaGalleryProps) {
  const surface = createMemo(() => props.surface ?? 'detail');
  const isCardSurface = createMemo(() => surface() === 'card');
  const orderedMedia = createMemo(() => {
    const ordered = sortMediaByOrder(props.media ?? []);
    return isCardSurface() ? prioritizePrimaryMedia(ordered) : ordered;
  });
  const mediaCount = createMemo(() => orderedMedia().length);
  const [shouldLoadVideo, setShouldLoadVideo] = createSignal(false);
  const [activeIndex, setActiveIndex] = createSignal(0);
  const [isPaused, setIsPaused] = createSignal(false);
  const [hasUserInteracted, setHasUserInteracted] = createSignal(false);
  const [isAutoScrolling, setIsAutoScrolling] = createSignal(false);
  let containerRef: HTMLDivElement | undefined;
  let trackRef: HTMLDivElement | undefined;
  let fallbackTimeout: ReturnType<typeof setTimeout> | null = null;
  let idleCallbackId: number | null = null;
  let scrollTimeout: ReturnType<typeof setTimeout> | null = null;
  let autoScrollInterval: ReturnType<typeof setInterval> | null = null;
  let autoScrollResetTimeout: ReturnType<typeof setTimeout> | null = null;

  const hasVideo = createMemo(() => orderedMedia().some((item) => item.media_type === 'video'));
  const canNavigate = createMemo(() => Boolean(props.showNavigation) && mediaCount() > 1);
  const allowAutoScroll = createMemo(() => mediaCount() > 1 && !hasVideo());
  const shouldDeferVideoUpgrade = createMemo(() => !isCardSurface());
  const usePrimaryDerivatives = (isPrimary: boolean) => isPrimary && posterDerivativesEnabled();

  // Items whose primary <img> already 404d at least once on a derivative
  // URL. Mirrors the PosterImage.tsx fallback: swap to the original src
  // and drop srcSet/sizes so the browser stops trying derivatives.
  const [fallbackIds, setFallbackIds] = createSignal<Set<string>>(new Set<string>());
  const markFallback = (id: string) => {
    setFallbackIds((prev) => {
      if (prev.has(id)) return prev;
      const next = new Set(prev);
      next.add(id);
      return next;
    });
  };
  createEffect(on(() => props.media, () => setFallbackIds(new Set<string>())));

  const buildItemSources = (
    sourceUrl: string,
    isPrimary: boolean,
    itemId: string,
  ): PosterImageSources => {
    if (fallbackIds().has(itemId)) return { src: sourceUrl };
    return buildPosterGridSources(sourceUrl, {
      useDerivatives: usePrimaryDerivatives(isPrimary),
    });
  };

  const firstMediaLoadingAttrs = (index: number) => {
    const eager = Boolean(props.eagerFirstMedia) && index === 0;
    return {
      loading: eager ? 'eager' : 'lazy',
      decoding: eager ? 'sync' : 'async',
      fetchpriority: eager ? 'high' : undefined,
    } as const;
  };

  const shouldRenderVideo = (index: number, videoUrl: string) => {
    if (!videoUrl) return false;
    if (isCardSurface()) {
      return activeIndex() === index && (shouldLoadVideo() || hasUserInteracted());
    }
    return shouldLoadVideo();
  };

  const shouldAutoScroll = () => {
    if (!allowAutoScroll()) return false;
    if (isPaused() || hasUserInteracted()) return false;
    if (typeof window === 'undefined') return false;
    if ('matchMedia' in window && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return false;
    }
    return true;
  };

  const canPrefetch = () => {
    if (typeof window === 'undefined') {
      return false;
    }
    const connection = getNavigatorConnection();
    if (!shouldPrefetch(connection)) {
      return false;
    }
    if ('matchMedia' in window && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return false;
    }
    return true;
  };

  const clearPrefetchTimers = () => {
    fallbackTimeout = clearTimeoutTimer(fallbackTimeout);
    if (
      idleCallbackId !== null &&
      typeof window !== 'undefined' &&
      'cancelIdleCallback' in window
    ) {
      window.cancelIdleCallback(idleCallbackId);
      idleCallbackId = null;
    }
  };

  const clearAutoScrollTimers = () => {
    autoScrollInterval = clearIntervalTimer(autoScrollInterval);
    autoScrollResetTimeout = clearTimeoutTimer(autoScrollResetTimeout);
  };

  const updateActiveIndex = () => {
    if (!trackRef) return;
    setActiveIndex(
      calculatePosterMediaActiveIndex(trackRef.scrollLeft, trackRef.clientWidth, mediaCount())
    );
  };

  const handleScroll = () => {
    if (isAutoScrolling()) {
      autoScrollResetTimeout = clearTimeoutTimer(autoScrollResetTimeout);
      autoScrollResetTimeout = setTimeout(() => {
        setIsAutoScrolling(false);
      }, AUTO_SCROLL_RESET_DELAY_MS);
    } else {
      setHasUserInteracted(true);
    }
    scrollTimeout = clearTimeoutTimer(scrollTimeout);
    scrollTimeout = setTimeout(updateActiveIndex, SCROLL_DEBOUNCE_MS);
  };

  const scrollToIndex = (index: number) => {
    if (!trackRef) return;
    const width = trackRef.clientWidth || 1;
    trackRef.scrollTo({ left: width * index, behavior: 'smooth' });
  };

  const moveBy = (delta: number) => {
    const next = activeIndex() + delta;
    if (next < 0 || next >= mediaCount()) return;
    setHasUserInteracted(true);
    scrollToIndex(next);
  };

  const autoAdvance = () => {
    const count = mediaCount();
    if (count <= 1) return;
    const nextIndex = calculateNextPosterMediaIndex(activeIndex(), count);
    setIsAutoScrolling(true);
    scrollToIndex(nextIndex);
    autoScrollResetTimeout = clearTimeoutTimer(autoScrollResetTimeout);
    autoScrollResetTimeout = setTimeout(() => {
      setIsAutoScrolling(false);
    }, AUTO_SCROLL_RESET_DELAY_MS * 4);
  };

  const schedulePrefetch = () => {
    if (shouldLoadVideo()) return;
    const load = () => {
      clearPrefetchTimers();
      setShouldLoadVideo(true);
    };

    if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
      idleCallbackId = window.requestIdleCallback(load, { timeout: PREFETCH_IDLE_TIMEOUT_MS });
      return;
    }

    fallbackTimeout = setTimeout(load, PREFETCH_FALLBACK_DELAY_MS);
  };

  createEffect(() => {
    if (!shouldDeferVideoUpgrade()) {
      setShouldLoadVideo(false);
      return;
    }

    if (!hasVideo() || !canPrefetch()) {
      return;
    }

    if (shouldLoadVideo()) return;

    if (typeof IntersectionObserver === 'undefined') {
      schedulePrefetch();
      return;
    }

    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          schedulePrefetch();
          obs.disconnect();
        }
      },
      { rootMargin: PREFETCH_ROOT_MARGIN }
    );

    if (containerRef) {
      obs.observe(containerRef);
    }

    onCleanup(() => {
      obs.disconnect();
    });
  });

  createEffect(() => {
    if (!hasVideo()) {
      setShouldLoadVideo(false);
    }
  });

  onMount(() => {
    if (trackRef) {
      trackRef.addEventListener('scroll', handleScroll, { passive: true });
    }
  });

  createEffect(() => {
    const count = mediaCount();
    if (count === 0) return;
    if (activeIndex() >= count) {
      setActiveIndex(count - 1);
    }
  });

  createEffect(() => {
    clearAutoScrollTimers();
    if (!shouldAutoScroll()) return;
    autoScrollInterval = setInterval(autoAdvance, AUTO_SCROLL_INTERVAL_MS);
  });

  onCleanup(() => {
    clearPrefetchTimers();
    scrollTimeout = clearTimeoutTimer(scrollTimeout);
    clearAutoScrollTimers();
    trackRef?.removeEventListener('scroll', handleScroll);
  });

  // Touch swipe support (works even with overflow-x: hidden on card surfaces).
  // Horizontal swipes > 50px that are dominant over vertical navigate the gallery.
  // Pull-to-refresh works via touch-action: pan-y on the gallery container.
  // Browser back/forward edge gestures are handled natively by the OS.
  const SWIPE_THRESHOLD = 50;
  let touchStartX = 0;
  let touchStartY = 0;

  const handleTouchStart = (e: TouchEvent) => {
    touchStartX = e.touches[0].clientX;
    touchStartY = e.touches[0].clientY;
  };

  const handleTouchEnd = (e: TouchEvent) => {
    if (props.surface !== 'card') return;
    const dx = e.changedTouches[0].clientX - touchStartX;
    const dy = e.changedTouches[0].clientY - touchStartY;
    if (Math.abs(dx) > SWIPE_THRESHOLD && Math.abs(dx) > Math.abs(dy) * 1.5) {
      setHasUserInteracted(true);
      moveBy(dx < 0 ? 1 : -1);
    }
  };

  return (
    <div
      ref={containerRef}
      class="poster-media-gallery"
      onPointerEnter={() => setIsPaused(true)}
      onPointerLeave={() => setIsPaused(false)}
      onFocusIn={() => setIsPaused(true)}
      onFocusOut={() => setIsPaused(false)}
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
    >
      <Show
        when={orderedMedia().length > 0}
        fallback={
          <img
            src={props.fallbackUrl}
            alt={props.title}
            class="poster-media-item-image"
            style={props.onImageClick ? { cursor: 'zoom-in' } : undefined}
            loading={props.eagerFirstMedia ? 'eager' : 'lazy'}
            decoding={props.eagerFirstMedia ? 'sync' : 'async'}
            fetchpriority={props.eagerFirstMedia ? 'high' : undefined}
            onClick={() => props.onImageClick?.(props.fallbackUrl)}
          />
        }
      >
        <div ref={trackRef} class="poster-media-track">
          <For each={orderedMedia()}>
            {(item, index) => {
              if (item.media_type === 'video') {
                const preview = item.preview_url ?? props.fallbackUrl;
                const videoUrl = item.media_url ?? '';
                const previewSources = createMemo(() =>
                  buildItemSources(preview, item.is_primary, item.id),
                );
                return (
                  <div class="poster-media-item">
                    <Show
                      when={shouldRenderVideo(index(), videoUrl)}
                      fallback={
                        <img
                          src={previewSources().src}
                          srcSet={previewSources().srcSet}
                          sizes={previewSources().sizes}
                          alt={`${props.title} video preview`}
                          class="poster-media-item-image"
                          loading={firstMediaLoadingAttrs(index()).loading}
                          decoding={firstMediaLoadingAttrs(index()).decoding}
                          fetchpriority={firstMediaLoadingAttrs(index()).fetchpriority}
                          onError={() => markFallback(item.id)}
                        />
                      }
                    >
                      <video
                        src={videoUrl}
                        poster={preview}
                        class="poster-media-item-video"
                        autoplay
                        loop
                        muted
                        controls={!isCardSurface()}
                        preload="metadata"
                        playsinline
                      />
                    </Show>
                  </div>
                );
              }

              const sourceUrl = item.media_url ?? props.fallbackUrl;
              const sources = createMemo(() =>
                buildItemSources(sourceUrl, item.is_primary, item.id),
              );
              return (
                <div class="poster-media-item">
                  <img
                    src={sources().src}
                    srcSet={sources().srcSet}
                    sizes={sources().sizes}
                    alt={props.title}
                    class="poster-media-item-image"
                    style={props.onImageClick ? { cursor: 'zoom-in' } : undefined}
                    loading={firstMediaLoadingAttrs(index()).loading}
                    decoding={firstMediaLoadingAttrs(index()).decoding}
                    fetchpriority={firstMediaLoadingAttrs(index()).fetchpriority}
                    onClick={() => props.onImageClick?.(sourceUrl)}
                    onError={() => markFallback(item.id)}
                  />
                </div>
              );
            }}
          </For>
        </div>
        <Show when={canNavigate()}>
          <div class="poster-media-nav">
            <button
              type="button"
              class="poster-media-nav-button"
              onClick={(event) => {
                event.preventDefault();
                event.stopPropagation();
                setHasUserInteracted(true);
                moveBy(-1);
              }}
              aria-label="Previous media"
              disabled={activeIndex() === 0}
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                fill="none"
                viewBox="0 0 24 24"
                stroke-width="1.5"
                stroke="currentColor"
                class="size-6"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  d="M15.75 19.5 8.25 12l7.5-7.5"
                />
              </svg>
            </button>
            <button
              type="button"
              class="poster-media-nav-button"
              onClick={(event) => {
                event.preventDefault();
                event.stopPropagation();
                setHasUserInteracted(true);
                moveBy(1);
              }}
              aria-label="Next media"
              disabled={activeIndex() >= mediaCount() - 1}
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                fill="none"
                viewBox="0 0 24 24"
                stroke-width="1.5"
                stroke="currentColor"
                class="size-6"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  d="m8.25 4.5 7.5 7.5-7.5 7.5"
                />
              </svg>
            </button>
          </div>
        </Show>
      </Show>
    </div>
  );
}

export default PosterMediaGallery;
