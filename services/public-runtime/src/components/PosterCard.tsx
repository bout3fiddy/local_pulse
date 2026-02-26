import { Show, createMemo } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { createEventPath, createEventSlug, getEventAccentColor, formatEventType } from '@/utils/event';
import { isActivationKey, isInteractiveElement } from '@/utils/keyboard';
import { formatPriceSummary } from '@/utils/pricing';
import PosterImage from '@/components/PosterImage';
import type { ExpansionOpenOptions } from '@/types/expansion';

interface PosterCardProps {
  event: EventSummary;
  onClick?: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onHover?: (event: EventSummary) => void;
  hidden?: boolean;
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

function getFirstGenre(event: EventSummary): string | null {
  const genres = event.genres;
  if (genres && genres.length > 0) return genres[0];
  return null;
}

function getSafeTextLength(value: string | null | undefined): number {
  return value?.trim().length ?? 0;
}

function formatLocationLabel(
  venueName: string | null | undefined,
  venueCity: string | null | undefined
): string | null {
  const venue = venueName?.trim() || null;
  const city = venueCity?.trim() || null;
  if (venue && city) return `${venue}, ${city}`;
  return venue ?? city;
}

function PosterCard(props: PosterCardProps) {
  let articleRef: HTMLElement | undefined;

  const accentColor = createMemo(() => getEventAccentColor(props.event));
  const venueName = createMemo(() => props.event.venue_name?.trim() || null);
  const venueCity = createMemo(() => props.event.venue_city?.trim() || null);
  const locationLabel = createMemo(() => formatLocationLabel(venueName(), venueCity()));
  const displayTitle = createMemo(() => {
    const stripped = stripTrailingVenueFromTitle(props.event.title, venueName());
    return stripped || props.event.title.trim();
  });
  const eventSlug = createMemo(() => createEventSlug(props.event));
  const eventPath = createMemo(() => createEventPath(props.event));
  const eventTypeLabel = createMemo(() => formatEventType(props.event.event_type));
  const genreTag = createMemo(() => getFirstGenre(props.event));
  const priceDisplay = createMemo(() => formatPriceSummary(props.event.pricing));
  const shouldShowLocation = createMemo(() => !!locationLabel());
  const useRoomyFooter = createMemo(() => {
    const titleLength = getSafeTextLength(displayTitle());
    const locationLength = shouldShowLocation() ? getSafeTextLength(locationLabel()) : 0;

    // Give long titles / detailed locations extra vertical room before overflow scrolling.
    return titleLength >= 24 || locationLength >= 20;
  });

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
        dateBadgeSize="sm"
        showLikeButton
        showCityBadge={false}
      />

      <div class="poster-card-footer" classList={{ 'poster-card-footer--roomy': useRoomyFooter() }}>
        <div class="poster-card-content">
          <Show when={eventTypeLabel() || genreTag()}>
            <div class="poster-card-tags" aria-label="Event tags">
              <Show when={eventTypeLabel()}>
                <span class="poster-card-type-tag" title={eventTypeLabel() ?? ''}>
                  {eventTypeLabel()}
                </span>
              </Show>
              <Show when={genreTag()}>
                <span class="poster-card-genre-tag" title={genreTag() ?? ''}>
                  {genreTag()}
                </span>
              </Show>
            </div>
          </Show>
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
          <Show when={shouldShowLocation()}>
            <p class="poster-card-location" title={locationLabel() ?? undefined}>
              <Show when={venueName()}>
                <span>{venueName()}</span>
                <Show when={venueCity()}>, </Show>
              </Show>
              <Show when={venueCity()}>
                <span class="poster-card-city">{venueCity()}</span>
              </Show>
            </p>
          </Show>
        </div>
        <Show when={priceDisplay()}>
          <span class="poster-card-price">{priceDisplay()}</span>
        </Show>
      </div>
    </article>
  );
}

export default PosterCard;
