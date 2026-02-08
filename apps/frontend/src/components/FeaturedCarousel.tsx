import { For, Show, createMemo } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import { getEventAccentColor } from '@/utils/event';
import { buildFeaturedSummary } from '@/utils/pulseScript';
import { isActivationKey, isInteractiveElement } from '@/utils/keyboard';
import PosterImage from '@/components/PosterImage';
import PulseScriptRenderer from '@/components/PulseScriptRenderer';
import type { ExpansionOpenOptions } from '@/types/expansion';

interface FeaturedCarouselProps {
  events: EventSummary[];
  details: Record<string, EventDetail> | null;
  onEventClick: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  activePosterId?: string | null;
}

function FeaturedCarousel(props: FeaturedCarouselProps) {
  return (
    <section class="featured-carousel">
      <div class="featured-carousel-header">
        <h2 class="featured-carousel-title">Featured Events</h2>
      </div>

      <div class="featured-carousel-viewport">
        <div class="featured-carousel-track">
          <For each={props.events}>
            {(event) => (
              <FeaturedCarouselCard
                event={event}
                detail={props.details?.[event.poster_id]}
                onEventClick={props.onEventClick}
                onEventHover={props.onEventHover}
                activePosterId={props.activePosterId}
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
}

function collapseFeaturedSummaryText(markdown: string): string {
  if (!markdown) return '';

  return markdown
    .replace(/!\[([^\]]*)\]\([^)]+\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/^\s*(?:[-*+]|\d+\.)\s+/gm, '')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/[*_~]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

const FOCUS_THRESHOLD_PX = 48;

function FeaturedCarouselCard(props: FeaturedCarouselCardProps) {
  let cardRef: HTMLElement | undefined;

  const accentColor = createMemo(() => getEventAccentColor(props.event));
  const summary = createMemo(() =>
    buildFeaturedSummary(
      props.detail?.poster?.compiled_pulse_script,
      props.detail?.event?.description
    )
  );
  const summaryText = createMemo(() => collapseFeaturedSummaryText(summary()));

  const handleCardClick = () => {
    if (!cardRef) {
      props.onEventClick(props.event, { source: 'featured' });
      return;
    }

    const track = cardRef.parentElement as HTMLElement | null;
    if (!track) {
      props.onEventClick(props.event, { source: 'featured', anchorEl: cardRef });
      return;
    }

    const cardRect = cardRef.getBoundingClientRect();
    const trackVisibleLeft = track.getBoundingClientRect().left;
    const trackVisibleRight = trackVisibleLeft + track.clientWidth;

    const cardFullyVisible =
      cardRect.left >= trackVisibleLeft - FOCUS_THRESHOLD_PX &&
      cardRect.right <= trackVisibleRight + FOCUS_THRESHOLD_PX;

    if (!cardFullyVisible) {
      cardRef.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
      return;
    }

    props.onEventClick(props.event, { source: 'featured', anchorEl: cardRef });
  };

  const handleKeyDown = (event: KeyboardEvent) => {
    if (!isActivationKey(event)) return;
    if (isInteractiveElement(event.target as HTMLElement | null)) return;
    event.preventDefault();
    handleCardClick();
  };

  const handlePrefetch = () => {
    props.onEventHover?.(props.event);
  };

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
            <p class="featured-card-summary-text">{summaryText()}</p>
            <PulseScriptRenderer markdown={summary()} class="featured-card-script" compact={true} />
          </Show>
        </div>
      </div>
    </article>
  );
}

export default FeaturedCarousel;
