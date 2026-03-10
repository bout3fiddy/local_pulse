import { For, Show, createMemo, createSignal, onCleanup, onMount } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import { getEventAccentColor } from '@/utils/event';
import { buildFeaturedSummary } from '@/utils/pulseScript';
import { isActivationKey, isInteractiveElement } from '@/utils/keyboard';
import PosterImage from '@/components/PosterImage';
import PulseScriptRenderer from '@/components/PulseScriptRenderer';
import type { ExpansionAnchor, ExpansionOpenOptions } from '@/types/expansion';

interface FeaturedCarouselProps {
  events: EventSummary[];
  details: Record<string, EventDetail> | null;
  title?: string;
  onEventClick: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  activePosterId?: string | null;
}

function FeaturedCarousel(props: FeaturedCarouselProps) {
  return (
    <section class="featured-carousel">
      <div class="featured-carousel-header">
        <h2 class="featured-carousel-title">{props.title ?? 'Featured Events'}</h2>
      </div>

      <div class="featured-carousel-viewport">
        <div class="featured-carousel-track">
          <For each={props.events}>
            {(event, index) => (
              <FeaturedCarouselCard
                event={event}
                detail={props.details?.[event.poster_id]}
                onEventClick={props.onEventClick}
                onEventHover={props.onEventHover}
                activePosterId={props.activePosterId}
                eagerPoster={index() === 0}
              />
            )}
          </For>
        </div>
      </div>
    </section>
  );
}

interface FeaturedCarouselCardProps {
  event: EventSummary;
  detail?: EventDetail;
  onEventClick: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  activePosterId?: string | null;
  eagerPoster?: boolean;
}

const FOCUS_THRESHOLD_PX = 48;

function FeaturedCarouselCard(props: FeaturedCarouselCardProps) {
  let cardRef: HTMLElement | undefined;
  const [cachedAnchor, setCachedAnchor] = createSignal<ExpansionAnchor | null>(null);
  const [cardFullyVisible, setCardFullyVisible] = createSignal<boolean | null>(null);

  const accentColor = createMemo(() => getEventAccentColor(props.event));
  const summary = createMemo(() =>
    buildFeaturedSummary(
      props.detail?.poster?.compiled_pulse_script,
      props.detail?.event?.description,
      props.detail?.poster?.overall_theme ?? props.detail?.event?.overall_theme,
      props.detail?.poster?.atmosphere,
    )
  );

  const resetInteractionState = () => {
    setCachedAnchor(null);
    setCardFullyVisible(null);
  };

  const measureInteractionState = () => {
    if (!cardRef) return;

    const track = cardRef.parentElement as HTMLElement | null;
    if (!track) return;

    const cardRect = cardRef.getBoundingClientRect();
    const trackRect = track.getBoundingClientRect();
    const trackVisibleRight = trackRect.left + track.clientWidth;
    const styles = getComputedStyle(cardRef);
    const radiusPx = Number.parseFloat(styles.borderTopLeftRadius);

    const anchor: ExpansionAnchor = {
      posterId: props.event.poster_id,
      source: 'featured',
      rect: {
        top: cardRect.top,
        left: cardRect.left,
        width: cardRect.width,
        height: cardRect.height,
      },
      radiusPx: Number.isFinite(radiusPx) ? radiusPx : 0,
    };

    const fullyVisible =
      cardRect.left >= trackRect.left - FOCUS_THRESHOLD_PX
      && cardRect.right <= trackVisibleRight + FOCUS_THRESHOLD_PX;

    return { anchor, fullyVisible };
  };

  const captureInteractionState = () => {
    const state = measureInteractionState();
    if (!state) return;
    setCachedAnchor(state.anchor);
    setCardFullyVisible(state.fullyVisible);
  };

  const handleCardClick = () => {
    if (!cardRef) {
      props.onEventClick(props.event, { source: 'featured' });
      return;
    }

    let anchor = cachedAnchor();
    let fullyVisible = cardFullyVisible();

    if (!anchor || fullyVisible === null) {
      const measuredState = measureInteractionState();
      if (measuredState) {
        anchor = measuredState.anchor;
        fullyVisible = measuredState.fullyVisible;
        setCachedAnchor(measuredState.anchor);
        setCardFullyVisible(measuredState.fullyVisible);
      }
    }

    if (fullyVisible === false) {
      cardRef.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
      return;
    }

    props.onEventClick(props.event, anchor
      ? { source: 'featured', anchor }
      : { source: 'featured', anchorEl: cardRef });
  };

  const handleKeyDown = (event: KeyboardEvent) => {
    if (!isActivationKey(event)) return;
    if (isInteractiveElement(event.target as HTMLElement | null)) return;
    event.preventDefault();
    handleCardClick();
  };

  const handlePrefetch = () => {
    captureInteractionState();
    props.onEventHover?.(props.event);
  };

  onMount(() => {
    const track = cardRef?.parentElement as HTMLElement | null;
    if (!track) return;

    track.addEventListener('scroll', resetInteractionState, { passive: true });
    window.addEventListener('resize', resetInteractionState);

    onCleanup(() => {
      track.removeEventListener('scroll', resetInteractionState);
      window.removeEventListener('resize', resetInteractionState);
    });
  });

  return (
    <article
      class="featured-carousel-card"
      classList={{ 'featured-carousel-card--hidden': props.activePosterId === props.event.poster_id }}
      style={{ '--accent-color': accentColor() }}
      onClick={handleCardClick}
      onKeyDown={handleKeyDown}
      onPointerEnter={handlePrefetch}
      onFocus={handlePrefetch}
      tabIndex={0}
      role="button"
      aria-label={`${props.detail?.event?.title ?? props.event.title} details`}
      aria-haspopup="dialog"
      ref={cardRef}
    >
      <div class="featured-card-poster">
        <PosterImage
          event={props.event}
          class="featured-card-poster-image"
          dateBadgeSize="sm"
          eager={props.eagerPoster}
        />
      </div>

      <div class="featured-card-body">
        <h3 class="featured-card-title event-title-display">{props.detail?.event?.title ?? props.event.title}</h3>

        <div class="featured-card-description">
          <Show
            when={summary()}
            fallback={(
              <p class="featured-card-fallback">Description unavailable.</p>
            )}
          >
            <PulseScriptRenderer markdown={summary()} class="featured-card-script" compact={true} />
          </Show>
        </div>
      </div>
    </article>
  );
}

export function FeaturedCarouselSkeleton() {
  return (
    <section class="featured-carousel" aria-hidden="true">
      <div class="featured-carousel-header">
        <div class="h-6 w-48 bg-bg-tertiary/50 rounded animate-pulse" />
      </div>
      <div class="featured-carousel-viewport">
        <div class="featured-carousel-track">
          <article class="featured-carousel-card featured-carousel-card--skeleton">
            <div class="featured-card-poster">
              <div class="poster-image-panel featured-card-poster-image">
                <div class="poster-loading" />
              </div>
            </div>
            <div class="featured-card-body">
              <div class="h-6 w-3/4 bg-bg-tertiary/50 rounded animate-pulse" />
              <div class="h-4 w-full bg-bg-tertiary/30 rounded animate-pulse mt-3" />
              <div class="h-4 w-5/6 bg-bg-tertiary/30 rounded animate-pulse mt-2" />
              <div class="h-4 w-2/3 bg-bg-tertiary/30 rounded animate-pulse mt-2" />
            </div>
          </article>
        </div>
      </div>
    </section>
  );
}

export default FeaturedCarousel;
