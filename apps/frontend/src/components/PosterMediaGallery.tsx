import { For, Show, createEffect, createMemo, createSignal, onCleanup, onMount } from 'solid-js';
import type { PosterMedia } from '@/types/event';
import { buildPosterGridSources } from '@/utils/imageSources';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';

interface PosterMediaGalleryProps {
  media: PosterMedia[] | null | undefined;
  fallbackUrl: string;
  title: string;
  viewTransitionName?: string;
  showNavigation?: boolean;
}

const PREFETCH_ROOT_MARGIN = '240px';
const PREFETCH_IDLE_TIMEOUT_MS = 2000;
const PREFETCH_FALLBACK_DELAY_MS = 600;
const SCROLL_DEBOUNCE_MS = 40;

function sortMedia(media: PosterMedia[]): PosterMedia[] {
  return [...media].sort((a, b) => {
    const order = a.sort_order - b.sort_order;
    if (order !== 0) return order;
    return a.id.localeCompare(b.id);
  });
}

function PosterMediaGallery(props: PosterMediaGalleryProps) {
  const orderedMedia = createMemo(() => sortMedia(props.media ?? []));
  const mediaCount = createMemo(() => orderedMedia().length);
  const primaryMediaId = createMemo(() => {
    const media = orderedMedia();
    if (media.length === 0) return null;
    const primary = media.find((item) => item.is_primary);
    return primary?.id ?? media[0]?.id ?? null;
  });
  const [shouldLoadVideo, setShouldLoadVideo] = createSignal(false);
  const [activeIndex, setActiveIndex] = createSignal(0);
  let containerRef: HTMLDivElement | undefined;
  let trackRef: HTMLDivElement | undefined;
  let fallbackTimeout: ReturnType<typeof setTimeout> | null = null;
  let idleCallbackId: number | null = null;
  let observer: IntersectionObserver | null = null;
  let scrollTimeout: ReturnType<typeof setTimeout> | null = null;

  const hasVideo = createMemo(() => orderedMedia().some((item) => item.media_type === 'video'));
  const canNavigate = createMemo(() => Boolean(props.showNavigation) && mediaCount() > 1);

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
    if (fallbackTimeout) {
      clearTimeout(fallbackTimeout);
      fallbackTimeout = null;
    }
    if (
      idleCallbackId !== null &&
      typeof window !== 'undefined' &&
      'cancelIdleCallback' in window
    ) {
      window.cancelIdleCallback(idleCallbackId);
      idleCallbackId = null;
    }
  };

  const updateActiveIndex = () => {
    if (!trackRef) return;
    const width = trackRef.clientWidth || 1;
    const index = Math.round(trackRef.scrollLeft / width);
    setActiveIndex(Math.max(0, Math.min(index, mediaCount() - 1)));
  };

  const handleScroll = () => {
    if (!canNavigate()) return;
    if (scrollTimeout) clearTimeout(scrollTimeout);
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
    scrollToIndex(next);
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

  onMount(() => {
    if (!hasVideo() || !canPrefetch()) {
      return;
    }

    if (typeof IntersectionObserver === 'undefined') {
      schedulePrefetch();
      return;
    }

    observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          schedulePrefetch();
          observer?.disconnect();
        }
      },
      { rootMargin: PREFETCH_ROOT_MARGIN }
    );

    if (containerRef) {
      observer.observe(containerRef);
    }
  });

  onMount(() => {
    if (trackRef) {
      trackRef.addEventListener('scroll', handleScroll, { passive: true });
    }
  });

  createEffect(() => {
    if (!canNavigate()) return;
    const count = mediaCount();
    if (count === 0) return;
    if (activeIndex() >= count) {
      setActiveIndex(count - 1);
    }
  });

  onCleanup(() => {
    observer?.disconnect();
    observer = null;
    clearPrefetchTimers();
    if (scrollTimeout) {
      clearTimeout(scrollTimeout);
      scrollTimeout = null;
    }
    trackRef?.removeEventListener('scroll', handleScroll);
  });

  return (
    <div ref={containerRef} class="poster-media-gallery">
      <Show
        when={orderedMedia().length > 0}
        fallback={
          <img
            src={props.fallbackUrl}
            alt={props.title}
            class="poster-media-item-image"
            loading="lazy"
            decoding="async"
            style={
              props.viewTransitionName
                ? { 'view-transition-name': props.viewTransitionName }
                : undefined
            }
          />
        }
      >
        <div ref={trackRef} class="poster-media-track">
          <For each={orderedMedia()}>
            {(item) => {
              const isPrimary = () => primaryMediaId() === item.id;
              const transitionStyle = () =>
                isPrimary() && props.viewTransitionName
                  ? { 'view-transition-name': props.viewTransitionName }
                  : undefined;
              if (item.media_type === 'video') {
                const preview = item.preview_url ?? props.fallbackUrl;
                const videoUrl = item.media_url ?? '';
                return (
                  <div class="poster-media-item">
                    <Show
                      when={shouldLoadVideo() && videoUrl}
                      fallback={
                        <img
                          src={preview}
                          alt={`${props.title} video preview`}
                          class="poster-media-item-image"
                          loading="lazy"
                          decoding="async"
                          style={transitionStyle()}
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
                        controls
                        preload="metadata"
                        playsinline
                      />
                    </Show>
                  </div>
                );
              }

              const sourceUrl = item.media_url ?? props.fallbackUrl;
              const useDerivatives = item.is_primary;
              const sources = buildPosterGridSources(sourceUrl, { useDerivatives });
              return (
                <div class="poster-media-item">
                  <img
                    src={sources.src}
                    srcSet={sources.srcSet}
                    sizes={sources.sizes}
                    alt={props.title}
                    class="poster-media-item-image"
                    loading="lazy"
                    decoding="async"
                    style={transitionStyle()}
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
                moveBy(-1);
              }}
              aria-label="Previous media"
              disabled={activeIndex() === 0}
            >
              <svg class="poster-media-nav-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
              </svg>
            </button>
            <button
              type="button"
              class="poster-media-nav-button"
              onClick={(event) => {
                event.preventDefault();
                event.stopPropagation();
                moveBy(1);
              }}
              aria-label="Next media"
              disabled={activeIndex() >= mediaCount() - 1}
            >
              <svg class="poster-media-nav-icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
              </svg>
            </button>
          </div>
        </Show>
      </Show>
    </div>
  );
}

export default PosterMediaGallery;
