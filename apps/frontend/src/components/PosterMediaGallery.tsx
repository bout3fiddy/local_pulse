import { For, Show, createMemo, createSignal, onCleanup, onMount } from 'solid-js';
import type { PosterMedia } from '@/types/event';
import { buildPosterGridSources } from '@/utils/imageSources';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';

interface PosterMediaGalleryProps {
  media: PosterMedia[] | null | undefined;
  fallbackUrl: string;
  title: string;
  viewTransitionName?: string;
}

const PREFETCH_ROOT_MARGIN = '240px';
const PREFETCH_IDLE_TIMEOUT_MS = 2000;
const PREFETCH_FALLBACK_DELAY_MS = 600;

function sortMedia(media: PosterMedia[]): PosterMedia[] {
  return [...media].sort((a, b) => {
    const order = a.sort_order - b.sort_order;
    if (order !== 0) return order;
    return a.id.localeCompare(b.id);
  });
}

function PosterMediaGallery(props: PosterMediaGalleryProps) {
  const orderedMedia = createMemo(() => sortMedia(props.media ?? []));
  const primaryMediaId = createMemo(() => {
    const media = orderedMedia();
    if (media.length === 0) return null;
    const primary = media.find((item) => item.is_primary);
    return primary?.id ?? media[0]?.id ?? null;
  });
  const [shouldLoadVideo, setShouldLoadVideo] = createSignal(false);
  let containerRef: HTMLDivElement | undefined;
  let fallbackTimeout: ReturnType<typeof setTimeout> | null = null;
  let idleCallbackId: number | null = null;
  let observer: IntersectionObserver | null = null;

  const hasVideo = createMemo(() => orderedMedia().some((item) => item.media_type === 'video'));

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

  onCleanup(() => {
    observer?.disconnect();
    observer = null;
    clearPrefetchTimers();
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
        <div class="poster-media-track">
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
      </Show>
    </div>
  );
}

export default PosterMediaGallery;
