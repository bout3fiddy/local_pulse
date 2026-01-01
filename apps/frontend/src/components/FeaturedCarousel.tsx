import { For, Show, createMemo } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import { getEventAccentColor } from '@/utils/event';
import { extractPulseScriptSummary } from '@/utils/pulseScript';
import { shareEventLink } from '@/utils/share';
import { isActivationKey, isInteractiveElement } from '@/utils/keyboard';
import PosterImage from '@/components/PosterImage';
import PulseScriptRenderer from '@/components/PulseScriptRenderer';
import { Button } from '@/components/ui';

interface FeaturedCarouselProps {
  events: EventSummary[];
  details: Record<string, EventDetail> | null;
  onEventClick: (event: EventSummary) => void;
}

const SCROLL_RATIO = 0.9;
const FOCUS_THRESHOLD_PX = 48;

function FeaturedCarousel(props: FeaturedCarouselProps) {
  let trackRef: HTMLDivElement | undefined;

  const handleScroll = (direction: number) => {
    if (!trackRef) return;
    trackRef.scrollBy({
      left: trackRef.clientWidth * SCROLL_RATIO * direction,
      behavior: 'smooth',
    });
  };

  return (
    <section class="featured-carousel">
      <div class="featured-carousel-header">
        <h2 class="featured-carousel-title">Featured Events</h2>
        <p class="featured-carousel-subtitle">Upcoming highlights</p>
      </div>

      <div class="featured-carousel-viewport">
        <button
          type="button"
          class="featured-carousel-nav featured-carousel-nav--prev"
          onClick={() => handleScroll(-1)}
          aria-label="Previous featured event"
        >
          ‹
        </button>
        <button
          type="button"
          class="featured-carousel-nav featured-carousel-nav--next"
          onClick={() => handleScroll(1)}
          aria-label="Next featured event"
        >
          ›
        </button>

        <div class="featured-carousel-track" ref={trackRef}>
          <For each={props.events}>
            {(event) => (
              <FeaturedCarouselCard
                event={event}
                detail={props.details?.[event.poster_id]}
                onEventClick={props.onEventClick}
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
  onEventClick: (event: EventSummary) => void;
}

function FeaturedCarouselCard(props: FeaturedCarouselCardProps) {
  let cardRef: HTMLElement | undefined;

  const accentColor = createMemo(() => getEventAccentColor(props.event));
  const summary = createMemo(() => {
    const script = props.detail?.poster?.compiled_pulse_script ?? '';
    return extractPulseScriptSummary(script);
  });

  const handleShare = (e: MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    void shareEventLink(props.event);
  };

  const handleSeeMore = (e: MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    props.onEventClick(props.event);
  };

  const handleCardClick = () => {
    if (!cardRef) {
      props.onEventClick(props.event);
      return;
    }

    const track = cardRef.parentElement as HTMLElement | null;
    if (!track) {
      props.onEventClick(props.event);
      return;
    }

    const trackRect = track.getBoundingClientRect();
    const cardRect = cardRef.getBoundingClientRect();
    const offset = Math.abs(cardRect.left - trackRect.left);

    if (offset > FOCUS_THRESHOLD_PX) {
      cardRef.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
      return;
    }

    props.onEventClick(props.event);
  };

  const handleKeyDown = (event: KeyboardEvent) => {
    if (!isActivationKey(event)) return;
    if (isInteractiveElement(event.target as HTMLElement | null)) return;
    event.preventDefault();
    handleCardClick();
  };

  return (
    <article
      class="featured-carousel-card"
      style={{ '--accent-color': accentColor() }}
      onClick={handleCardClick}
      onKeyDown={handleKeyDown}
      tabIndex={0}
      role="button"
      aria-label={`${props.event.title} details`}
      aria-haspopup="dialog"
      ref={cardRef}
    >
      <div class="featured-card-poster">
        <PosterImage event={props.event} class="featured-card-poster-image" />
      </div>

      <div class="featured-card-body">
        <div class="featured-card-actions">
          <Button variant="ghost" size="sm" onClick={handleShare} class="featured-card-share">
            <span>📤</span>
            <span>SHARE</span>
          </Button>
        </div>

        <h3 class="featured-card-title event-title-display">{props.event.title}</h3>

        <div class="featured-card-description">
          <Show
            when={summary()}
            fallback={(
              <p class="featured-card-fallback">Description unavailable.</p>
            )}
          >
            <PulseScriptRenderer markdown={summary()} class="featured-card-script" />
          </Show>
        </div>

        <div class="featured-card-footer">
          <Button variant="secondary" size="sm" onClick={handleSeeMore}>
            See more
          </Button>
        </div>
      </div>
    </article>
  );
}

export default FeaturedCarousel;
