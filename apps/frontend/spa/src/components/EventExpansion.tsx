import { Show, For, createResource, onMount, onCleanup, createMemo } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { fetchEventDetail } from '@/lib/api';
import PulseScriptRenderer from './PulseScriptRenderer';

interface EventExpansionProps {
  event: EventSummary;
  onClose: () => void;
}

function formatSingleDate(isoString: string): { month: string; day: number } {
  const date = new Date(isoString);
  const month = date.toLocaleDateString('en-US', { month: 'short' }).toUpperCase();
  const day = date.getDate();
  return { month, day };
}

function stripTitleFromMarkdown(markdown: string): string {
  return markdown.replace(/^#\s+.+$/m, '').trim();
}

function createSlug(text: string, maxLength: number = 50): string {
  if (!text) return '';
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, maxLength);
}

function EventExpansion(props: EventExpansionProps) {
  const [eventDetail] = createResource(
    () => props.event.poster_id,
    fetchEventDetail
  );

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      props.onClose();
    }
  };

  onMount(() => {
    document.addEventListener('keydown', handleKeyDown);
    document.body.classList.add('has-expanded-card');
  });

  onCleanup(() => {
    document.removeEventListener('keydown', handleKeyDown);
    document.body.classList.remove('has-expanded-card');
  });

  const handleShare = () => {
    const citySlug = props.event.venue_city ? createSlug(props.event.venue_city) : null;
    const eventSlug = createSlug(props.event.title);
    
    const url = citySlug 
      ? `${window.location.origin}/events/${citySlug}/${eventSlug}/`
      : `${window.location.origin}/event/${props.event.poster_id}`;
    
    if (navigator.share) {
      navigator.share({
        title: props.event.title,
        url: url,
      });
    } else {
      navigator.clipboard.writeText(url);
    }
  };

  const handleBackdropClick = (e: MouseEvent) => {
    if ((e.target as HTMLElement).classList.contains('expanded-overlay-backdrop')) {
      props.onClose();
    }
  };

  const dateBadge = createMemo(() => {
    const datetime = props.event.event_datetime;
    const datetimes = props.event.event_datetimes;
    
    if (datetimes && datetimes.length > 1) {
      return {
        isMultiDate: true,
        dates: [formatSingleDate(datetimes[0]), formatSingleDate(datetimes[datetimes.length - 1])],
      };
    }
    if (datetime) {
      return {
        isMultiDate: false,
        dates: [formatSingleDate(datetime)],
      };
    }
    return null;
  });

  const displayLocation = createMemo(() => {
    if (props.event.venue_city) return props.event.venue_city.toUpperCase();
    if (props.event.venue_name) return props.event.venue_name.toUpperCase();
    if (props.event.location) {
      const parts = props.event.location.split(',');
      return (parts.length > 1 ? parts[parts.length - 1].trim() : parts[0].trim()).toUpperCase();
    }
    return null;
  });

  const genreTags = createMemo(() => {
    const detail = eventDetail();
    if (!detail?.event) return [];
    
    const tags: string[] = [];
    if (detail.event.genres) tags.push(...detail.event.genres);
    if (detail.event.vision_context?.genres) tags.push(...detail.event.vision_context.genres);
    
    return [...new Set(tags)].slice(0, 6);
  });

  const moodTags = createMemo(() => {
    const detail = eventDetail();
    if (!detail?.event) return [];
    
    const tags: string[] = [];
    if (detail.event.moods) tags.push(...detail.event.moods);
    if (detail.event.vision_context?.moods) tags.push(...detail.event.vision_context.moods);
    
    return [...new Set(tags)].slice(0, 5);
  });

  const eventType = createMemo(() => {
    const detail = eventDetail();
    return detail?.event?.vision_context?.event_type || 
           detail?.event?.overall_theme || 
           props.event.vision_context?.event_type ||
           props.event.overall_theme ||
           null;
  });

  return (
    <div 
      class="expanded-overlay-backdrop" 
      onClick={handleBackdropClick}
    >
      <div class="expanded-overlay-container">
        <button
          type="button"
          class="expanded-close-btn"
          onClick={props.onClose}
          aria-label="Close"
        >
          ✕
        </button>

        <div class="expanded-layout">
          <div class="expanded-poster-column">
            <div class="expanded-poster-image-container">
              <img
                src={props.event.poster_url}
                alt={props.event.title}
                class="expanded-poster-image"
              />
              
              <Show when={dateBadge()}>
                <div class={`expanded-date-badge ${dateBadge()!.isMultiDate ? 'has-multiple-dates' : ''}`}>
                  <Show when={!dateBadge()!.isMultiDate} fallback={
                    <>
                      <div class="date-badge-item">
                        <span class="date-badge-day">{dateBadge()!.dates[0].day}</span>
                        <span class="date-badge-month">{dateBadge()!.dates[0].month}</span>
                      </div>
                      <span class="date-badge-separator">–</span>
                      <div class="date-badge-item">
                        <span class="date-badge-day">{dateBadge()!.dates[1].day}</span>
                        <span class="date-badge-month">{dateBadge()!.dates[1].month}</span>
                      </div>
                    </>
                  }>
                    <div class="date-badge-item">
                      <span class="date-badge-day">{dateBadge()!.dates[0].day}</span>
                      <span class="date-badge-month">{dateBadge()!.dates[0].month}</span>
                    </div>
                  </Show>
                </div>
              </Show>
              
              <Show when={displayLocation()}>
                <div class="expanded-venue-location-badge">
                  <span>{displayLocation()}</span>
                </div>
              </Show>
            </div>
          </div>

          <div class="expanded-content-column">
            <Show
              when={!eventDetail.loading && eventDetail()}
              fallback={
                <div class="expanded-loading">
                  <div class="expanded-loading-spinner" />
                  <div class="expanded-loading-text">LOADING...</div>
                </div>
              }
            >
              <h1 class="expanded-title">{props.event.title.toUpperCase()}</h1>

              <div class="expanded-actions">
                <button
                  type="button"
                  class="expanded-share-btn"
                  onClick={handleShare}
                >
                  <span class="share-icon">📤</span>
                  <span>SHARE</span>
                </button>
                
                <Show when={eventType()}>
                  <span class="expanded-event-type-tag">{eventType()!.toUpperCase()}</span>
                </Show>
              </div>

              <Show when={genreTags().length > 0}>
                <div class="expanded-tags-row expanded-genre-row">
                  <For each={genreTags()}>
                    {(tag) => (
                      <span class="expanded-tag expanded-tag-genre">{tag.toUpperCase()}</span>
                    )}
                  </For>
                </div>
              </Show>

              <Show when={moodTags().length > 0}>
                <div class="expanded-tags-row expanded-mood-row">
                  <For each={moodTags()}>
                    {(tag) => (
                      <span class="expanded-tag expanded-tag-mood">{tag.toUpperCase()}</span>
                    )}
                  </For>
                </div>
              </Show>

              <div class="expanded-divider" />

              <div class="expanded-content-body pulse-script-rendered">
                <Show
                  when={eventDetail()?.poster?.compiled_pulse_script}
                  fallback={<FallbackEventContent event={eventDetail()!} />}
                >
                  <PulseScriptRenderer
                    markdown={stripTitleFromMarkdown(eventDetail()!.poster!.compiled_pulse_script!)}
                  />
                </Show>
              </div>
            </Show>
          </div>
        </div>
      </div>
    </div>
  );
}

function FallbackEventContent(props: { event: any }) {
  const event = () => props.event.event;
  const venue = () => props.event.venue;
  const performers = () => props.event.performers || [];

  const formatDate = (isoString: string) => {
    const date = new Date(isoString);
    return date.toLocaleDateString('en-US', {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  };

  const formatTime = (isoString: string) => {
    const date = new Date(isoString);
    return date.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  return (
    <div class="fallback-event-content">
      <Show when={event().description}>
        <p class="expanded-description">{event().description}</p>
      </Show>

      <div class="expanded-info-section">
        <span class="expanded-section-header">[ EVENT INFO ]</span>

        <Show when={event().event_datetime}>
          <div class="expanded-info-row">
            <span class="expanded-info-label">DATE</span>
            <span class="expanded-info-value">{formatDate(event().event_datetime)}</span>
          </div>
          <div class="expanded-info-row">
            <span class="expanded-info-label">TIME</span>
            <span class="expanded-info-value">{formatTime(event().event_datetime)}</span>
          </div>
        </Show>

        <Show when={event().pricing}>
          <div class="expanded-info-row">
            <span class="expanded-info-label">PRICE</span>
            <span class="expanded-info-value">{event().pricing}</span>
          </div>
        </Show>

        <Show when={event().ticketing_url}>
          <div class="expanded-info-row">
            <span class="expanded-info-label">TICKETS</span>
            <span class="expanded-info-value">
              <a href={event().ticketing_url} target="_blank" rel="noopener noreferrer" class="expanded-link">
                Get Tickets →
              </a>
            </span>
          </div>
        </Show>
      </div>

      <Show when={venue()}>
        <div class="expanded-venue-block">
          <span class="expanded-section-header">[ VENUE ]</span>
          <div class="expanded-venue-name">🏛 {venue().name.toUpperCase()}</div>
          <Show when={venue().google_places?.address}>
            <div class="expanded-venue-info">
              <a
                href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(venue().google_places.address)}`}
                target="_blank"
                rel="noopener noreferrer"
                class="expanded-venue-address-link"
              >
                {venue().google_places.address}
              </a>
            </div>
          </Show>
        </div>
      </Show>

      <Show when={performers().length > 0}>
        <div class="expanded-artists-block">
          <span class="expanded-section-header">[ ARTISTS ]</span>
          <div class="expanded-artists-list">
            <For each={performers().slice(0, 5)}>
              {(artist: any) => (
                <div class="expanded-artist-item">
                  <span class="expanded-artist-name">◆ {artist.name.toUpperCase()}</span>
                  <Show when={artist.description}>
                    <p class="expanded-artist-description">{artist.description}</p>
                  </Show>
                </div>
              )}
            </For>
          </div>
        </div>
      </Show>
    </div>
  );
}

export default EventExpansion;
