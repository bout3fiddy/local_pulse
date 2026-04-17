import { Show, createMemo } from 'solid-js';
import type { EventSummary } from '@localpulse/api-contracts';
import { createEventPath, createEventSlug, getEventAccentColor, formatEventType } from '@/utils/event';
import { isActivationKey, isInteractiveElement } from '@/utils/keyboard';
import { createTodayStatus } from '@/hooks/createTodayStatus';
import PosterImage from '@/components/PosterImage';
import DateBadge from '@/design-system/primitives/DateBadge';
import TodayBadge from '@/design-system/primitives/TodayBadge';
import type { ExpansionOpenOptions } from '@/types/expansion';

interface PosterCardProps {
  event: EventSummary;
  onClick?: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onHover?: (event: EventSummary) => void;
  onCalendarClick?: (event: EventSummary) => void;
  hidden?: boolean;
  eager?: boolean;
}

function normalizeTextForComparison(value: string | null | undefined): string {
  if (!value) return '';
  return value
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

function titleContainsVenue(title: string, venueName: string): boolean {
  const normalizedTitle = normalizeTextForComparison(title);
  const normalizedVenue = normalizeTextForComparison(venueName);

  if (!normalizedTitle || !normalizedVenue || normalizedVenue.length < 3) {
    return false;
  }

  if (normalizedTitle === normalizedVenue) {
    return true;
  }

  const escapedVenue = normalizedVenue.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const venuePattern = new RegExp(`(?:^|\\s)${escapedVenue}(?:$|\\s)`);
  return venuePattern.test(normalizedTitle);
}

function stripTrailingVenueFromTitle(title: string, venueName: string | null | undefined): string {
  const trimmedTitle = title.trim();
  if (!trimmedTitle || !venueName) return trimmedTitle;

  const marker = ' at ';
  const markerIndex = trimmedTitle.toLowerCase().lastIndexOf(marker);
  if (markerIndex <= 0) return trimmedTitle;

  const beforeMarker = trimmedTitle.slice(0, markerIndex).trim();
  const trailingSegment = trimmedTitle
    .slice(markerIndex + marker.length)
    .replace(/[.,;:!?]+$/g, '')
    .trim();

  if (!beforeMarker || !trailingSegment) return trimmedTitle;
  if (!titleContainsVenue(trailingSegment, venueName)) return trimmedTitle;
  return beforeMarker;
}


function PosterCard(props: PosterCardProps) {
  let articleRef: HTMLElement | undefined;

  const isToday = createTodayStatus(() => props.event);
  const accentColor = createMemo(() => getEventAccentColor(props.event));
  const venueName = createMemo(() => props.event.venue_name?.trim() || null);
  const displayTitle = createMemo(() => {
    const stripped = stripTrailingVenueFromTitle(props.event.title, venueName());
    return stripped || props.event.title.trim();
  });
  const eventSlug = createMemo(() => createEventSlug(props.event));
  const eventPath = createMemo(() => createEventPath(props.event));
  const eventTypeLabel = createMemo(() => formatEventType(props.event.event_type));

  const handlePrefetch = () => {
    props.onHover?.(props.event);
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (!isActivationKey(e)) return;
    if (isInteractiveElement(e.target as HTMLElement | null)) return;
    e.preventDefault();
    props.onClick?.(props.event, { anchorEl: e.currentTarget as HTMLElement });
  };

  const handleCardClick = (e: MouseEvent) => {
    if (isInteractiveElement(e.target as HTMLElement | null)) return;
    props.onClick?.(props.event, { anchorEl: e.currentTarget as HTMLElement });
  };

  const handleTitleLinkClick = (e: MouseEvent) => {
    if (e.defaultPrevented) return;
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    props.onClick?.(props.event, {
      anchorEl: articleRef ?? (e.currentTarget as HTMLElement),
    });
  };

  return (
    <article
      ref={articleRef}
      class="poster-card"
      classList={{ 'poster-card--hidden': !!props.hidden }}
      style={{ '--accent-color': accentColor() }}
      onClick={handleCardClick}
      onKeyDown={handleKeyDown}
      onPointerEnter={handlePrefetch}
      onFocus={handlePrefetch}
      tabIndex={0}
      role="button"
      aria-label={`${displayTitle()} details`}
      aria-haspopup="dialog"
      data-poster-id={props.event.poster_id}
      data-slug={eventSlug()}
    >
      <PosterImage
        event={props.event}
        showLikeButton
        showCityBadge={false}
        eager={props.eager}
      />

      <div class="poster-card-accent" />

      <div class="poster-card-footer">
        <DateBadge
          datetime={props.event.event_datetime}
          datetimes={props.event.event_datetimes}
          showTba
          size="sm"
          onClick={props.onCalendarClick ? () => props.onCalendarClick!(props.event) : undefined}
        />
        <div class="poster-card-info">
          <h3 class="poster-card-title">
            <a
              href={eventPath()}
              class="poster-card-title-link poster-card-title-link--clamped"
              onClick={handleTitleLinkClick}
              title={displayTitle()}
            >
              {displayTitle()}
            </a>
          </h3>
          <Show when={venueName() || isToday()}>
            <p class="poster-card-venue">
              <Show when={isToday()}><TodayBadge /></Show>
              {venueName()}
            </p>
          </Show>
          <Show when={eventTypeLabel()}>
            <p class="poster-card-type">{eventTypeLabel()}</p>
          </Show>
        </div>
      </div>
    </article>
  );
}

export default PosterCard;
