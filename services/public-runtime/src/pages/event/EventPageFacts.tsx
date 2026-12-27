import { For, Show, createSignal, type Accessor } from 'solid-js';
import InkIcon from '@/components/ui/InkIcon';
import type { EventScheduleDisplay } from './eventDateFormat';
import { splitVenueDisplay } from './eventPageUtils';

const COLLAPSED_DATES_LIMIT = 6;

interface EventPageFactsProps {
  schedule: Accessor<EventScheduleDisplay>;
  startTimeUnknown: Accessor<boolean>;
  statusText: Accessor<string | null>;
  venueName: Accessor<string | null>;
  venueCity: Accessor<string | null>;
  venueMapsUrl: Accessor<string | null>;
  price: Accessor<{ text: string; muted: boolean }>;
  kindLabel: Accessor<string>;
  tags: Accessor<string[]>;
  ticketingUrl: Accessor<string | null>;
  ticketingHost: Accessor<string | null>;
  isTicketUnavailable: Accessor<boolean>;
  copied: Accessor<boolean>;
  onTicketClick: () => void;
  onOpenCalendar: () => void;
  onShare: () => void;
}

export default function EventPageFacts(props: EventPageFactsProps) {
  const [datesExpanded, setDatesExpanded] = createSignal(false);

  const venue = () => splitVenueDisplay(props.venueName(), props.venueCity());
  // Collapsed, the list starts late enough to include today's date.
  const firstVisibleDate = () => {
    const { dateLines, todayLineIndex } = props.schedule();
    if (datesExpanded() || (todayLineIndex ?? 0) < COLLAPSED_DATES_LIMIT) return 0;
    return Math.min(todayLineIndex!, dateLines.length - COLLAPSED_DATES_LIMIT);
  };
  const visibleDateLines = () => {
    const lines = props.schedule().dateLines;
    if (datesExpanded()) return lines;
    return lines.slice(firstVisibleDate(), firstVisibleDate() + COLLAPSED_DATES_LIMIT);
  };
  const hasHiddenDates = () =>
    props.schedule().dateLines.length > COLLAPSED_DATES_LIMIT;

  return (
    <aside class="event-page-facts" aria-label="Event details">
      <dl class="event-page-facts-list ink-rule">
        <Show when={props.statusText()}>
          {(status) => (
            <div class="event-page-fact-row">
              <dt class="event-page-fact-label">Status</dt>
              <dd class="event-page-fact-value event-page-fact-value--strong">
                {status()}
              </dd>
            </div>
          )}
        </Show>

        <div class="event-page-fact-row">
          <dt class="event-page-fact-label">Date</dt>
          <dd class="event-page-fact-value event-page-fact-value--strong">
            <Show
              when={props.schedule().hasDate}
              fallback={<span>{props.schedule().dateLines[0]}</span>}
            >
              <button
                type="button"
                class="event-page-date-trigger"
                onClick={props.onOpenCalendar}
              >
                <span class="event-page-date-lines">
                  <For each={visibleDateLines()}>
                    {(line, idx) => (
                      <span class="event-page-date-line">
                        <Show when={firstVisibleDate() + idx() === props.schedule().todayLineIndex}>
                          <span class="event-page-today-prefix">Today</span>{' '}
                        </Show>
                        {line}
                      </span>
                    )}
                  </For>
                </span>
                <span class="event-page-calendar-hint">Add to calendar</span>
              </button>
              <Show when={hasHiddenDates()}>
                <button
                  type="button"
                  class="event-page-dates-toggle"
                  onClick={() => setDatesExpanded((v) => !v)}
                >
                  {datesExpanded()
                    ? 'Show fewer'
                    : `Show all ${props.schedule().dateLines.length} dates`}
                </button>
              </Show>
            </Show>
          </dd>
        </div>

        <Show when={props.schedule().timeText}>
          {(time) => (
            <div class="event-page-fact-row">
              <dt class="event-page-fact-label">Time</dt>
              <dd class="event-page-fact-value">{time()}</dd>
            </div>
          )}
        </Show>

        <Show when={props.startTimeUnknown()}>
          <div class="event-page-fact-row">
            <dt class="event-page-fact-label">Time</dt>
            <dd class="event-page-fact-value">
              We couldn't find the start time.
              <Show when={props.ticketingUrl()}>
                {(url) => (
                  <>
                    {' '}
                    <a
                      href={url()}
                      onClick={props.onTicketClick}
                      onAuxClick={(e) => e.button === 1 && props.onTicketClick()}
                      target="_blank"
                      rel="noopener noreferrer"
                      class="event-page-fact-link"
                    >
                      Check the event page
                    </a>
                  </>
                )}
              </Show>
            </dd>
          </div>
        </Show>

        <Show when={venue().linkText || venue().suffix}>
          <div class="event-page-fact-row">
            <dt class="event-page-fact-label">Venue</dt>
            <dd class="event-page-fact-value">
              <Show
                when={venue().linkText && props.venueMapsUrl()}
                fallback={
                  <>
                    {venue().linkText ?? ''}
                    {venue().suffix}
                  </>
                }
              >
                <a
                  href={props.venueMapsUrl()!}
                  target="_blank"
                  rel="noopener noreferrer"
                  class="event-page-fact-link"
                >
                  {venue().linkText}
                </a>
                {venue().suffix}
              </Show>
            </dd>
          </div>
        </Show>

        <Show when={!props.price().muted}>
          <div class="event-page-fact-row">
            <dt class="event-page-fact-label">Price</dt>
            <dd class="event-page-fact-value">{props.price().text}</dd>
          </div>
        </Show>

        <Show when={props.kindLabel()}>
          {(kind) => (
            <div class="event-page-fact-row">
              <dt class="event-page-fact-label">Kind</dt>
              <dd class="event-page-fact-value">{kind()}</dd>
            </div>
          )}
        </Show>

        <Show when={props.tags().length > 0}>
          <div class="event-page-fact-row">
            <dt class="event-page-fact-label">Tags</dt>
            <dd class="event-page-fact-value">{props.tags().join(', ')}</dd>
          </div>
        </Show>
      </dl>

      <div class="event-page-actions">
        <Show when={props.ticketingUrl()}>
          {(url) => (
            <div class="event-page-ticket-block">
              <a
                href={url()}
                onClick={props.onTicketClick}
                onAuxClick={(e) => e.button === 1 && props.onTicketClick()}
                target="_blank"
                rel="noopener noreferrer"
                class="event-page-ticket-btn"
                classList={{
                  'event-page-ticket-btn--outlined': props.isTicketUnavailable(),
                }}
              >
                <InkIcon name="ticket" class="event-page-ticket-icon" />
                {props.isTicketUnavailable() ? 'Ticket page' : 'Tickets'}
              </a>
              <Show when={props.ticketingHost()}>
                {(host) => (
                  <span class="event-page-ticket-host">{host()}</span>
                )}
              </Show>
            </div>
          )}
        </Show>

        <button
          type="button"
          class="event-page-share-btn"
          onClick={props.onShare}
        >
          {props.copied() ? 'Link copied' : 'Share'}
        </button>
      </div>
    </aside>
  );
}
