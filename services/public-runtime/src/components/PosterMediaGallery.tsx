import { For, Show, createEffect, createMemo, createSignal, on } from 'solid-js';
import type { PosterMedia } from '@localpulse/api-contracts';
import { buildPosterGridSources, posterDerivativesEnabled, type PosterImageSources } from '@/utils/imageSources';
import PosterMediaSlide from './PosterMediaSlide';
import { useGalleryAutoScroll } from './useGalleryAutoScroll';
import { useVideoPrefetch } from './useVideoPrefetch';

interface PosterMediaGalleryProps {
  media: PosterMedia[] | null | undefined;
  fallbackUrl: string;
  title: string;
  showNavigation?: boolean;
  surface?: 'card' | 'detail';
  eagerFirstMedia?: boolean;
  onImageClick?: (src: string) => void;
}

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
  const hasVideo = createMemo(() => orderedMedia().some((item) => item.media_type === 'video'));
  const canNavigate = createMemo(() => Boolean(props.showNavigation) && mediaCount() > 1);
  const allowAutoScroll = createMemo(() => mediaCount() > 1 && !hasVideo());

  const [containerRef, setContainerRef] = createSignal<HTMLDivElement>();
  const [trackRef, setTrackRef] = createSignal<HTMLDivElement>();

  const scroll = useGalleryAutoScroll({
    trackRef,
    mediaCount,
    allowAutoScroll,
    enableTouchSwipe: isCardSurface,
  });

  const shouldLoadVideo = useVideoPrefetch({
    containerRef,
    hasVideo,
    shouldDefer: () => !isCardSurface(),
    hasUserInteracted: scroll.hasUserInteracted,
  });

  const usePrimaryDerivatives = (isPrimary: boolean) =>
    isCardSurface() && isPrimary && posterDerivativesEnabled();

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
    if (!isCardSurface() || fallbackIds().has(itemId)) return { src: sourceUrl };
    return buildPosterGridSources(sourceUrl, {
      useDerivatives: usePrimaryDerivatives(isPrimary),
    });
  };

  const shouldRenderVideo = (index: number) => {
    if (isCardSurface()) {
      return scroll.activeIndex() === index && shouldLoadVideo();
    }
    return shouldLoadVideo();
  };

  return (
    <div
      ref={setContainerRef}
      class="poster-media-gallery"
      onPointerEnter={scroll.onPointerEnter}
      onPointerLeave={scroll.onPointerLeave}
      onFocusIn={scroll.onFocusIn}
      onFocusOut={scroll.onFocusOut}
      onTouchStart={scroll.onTouchStart}
      onTouchEnd={scroll.onTouchEnd}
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
        <div ref={setTrackRef} class="poster-media-track">
          <For each={orderedMedia()}>
            {(item, index) => (
              <PosterMediaSlide
                item={item}
                index={index()}
                fallbackUrl={props.fallbackUrl}
                title={props.title}
                eagerFirstMedia={Boolean(props.eagerFirstMedia)}
                isCardSurface={isCardSurface()}
                shouldRenderVideo={shouldRenderVideo(index())}
                buildSources={buildItemSources}
                onFallbackError={markFallback}
                onImageClick={props.onImageClick}
              />
            )}
          </For>
        </div>
        <Show when={canNavigate()}>
          <div class="poster-media-nav">
            <NavButton
              direction="prev"
              disabled={scroll.activeIndex() === 0}
              onActivate={() => scroll.moveBy(-1)}
            />
            <NavButton
              direction="next"
              disabled={scroll.activeIndex() >= mediaCount() - 1}
              onActivate={() => scroll.moveBy(1)}
            />
          </div>
        </Show>
      </Show>
    </div>
  );
}

export default PosterMediaGallery;

interface NavButtonProps {
  readonly direction: 'prev' | 'next';
  readonly disabled: boolean;
  readonly onActivate: () => void;
}

const NAV_PATHS: Record<NavButtonProps['direction'], { label: string; d: string }> = {
  prev: { label: 'Previous media', d: 'M15.75 19.5 8.25 12l7.5-7.5' },
  next: { label: 'Next media', d: 'm8.25 4.5 7.5 7.5-7.5 7.5' },
};

function NavButton(props: NavButtonProps) {
  const spec = () => NAV_PATHS[props.direction];
  return (
    <button
      type="button"
      class="poster-media-nav-button"
      onClick={(event) => {
        event.preventDefault();
        event.stopPropagation();
        props.onActivate();
      }}
      aria-label={spec().label}
      disabled={props.disabled}
    >
      <svg
        xmlns="http://www.w3.org/2000/svg"
        fill="none"
        viewBox="0 0 24 24"
        stroke-width="1.5"
        stroke="currentColor"
        class="size-6"
      >
        <path stroke-linecap="round" stroke-linejoin="round" d={spec().d} />
      </svg>
    </button>
  );
}
