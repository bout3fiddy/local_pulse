import { createResource, Show, createMemo, createSignal } from 'solid-js';
import { fetchEvents } from '@/lib/api';
import type { EventsQuery, EventsResponse, EventSummary } from '@/types/event';
import PosterGrid, { EmptyState, ErrorState } from '@/components/PosterGrid';
import EventExpansion from '@/components/EventExpansion';

function Landing() {
  const [expandedEvent, setExpandedEvent] = createSignal<EventSummary | null>(null);

  const [eventsData, { refetch }] = createResource(
    async (): Promise<EventsResponse> => {
      return await fetchEvents({ limit: 50 });
    }
  );

  const events = createMemo(() => eventsData()?.events ?? []);
  const isLoading = createMemo(() => eventsData.loading);
  const error = createMemo(() => eventsData.error);

  const handleEventClick = (event: EventSummary) => {
    setExpandedEvent(event);
  };

  const handleCloseExpansion = () => {
    setExpandedEvent(null);
  };

  const scrollToEvents = () => {
    document.getElementById('events')?.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <div class="landing-page">
      <section class="hero">
        <div class="hero-bg" />
        <div class="hero-content">
          <h1 class="hero-title">LOCAL PULSE</h1>
          <p class="hero-subtitle">
            Discover underground events, hidden venues, and the pulse of your city's creative scene.
          </p>
          <button type="button" class="hero-cta" onClick={scrollToEvents}>
            Explore Events
          </button>
        </div>
      </section>

      <section id="events">
        <Show
          when={!error()}
          fallback={
            <div class="max-w-7xl mx-auto px-4 py-8">
              <ErrorState
                error={error()?.message ?? 'Failed to load events'}
                onRetry={refetch}
              />
            </div>
          }
        >
          <Show
            when={!isLoading() && events().length === 0}
            fallback={
              <PosterGrid
                events={events()}
                loading={isLoading()}
                skeletonCount={12}
                onEventClick={handleEventClick}
              />
            }
          >
            <div class="max-w-7xl mx-auto px-4 py-8">
              <EmptyState />
            </div>
          </Show>
        </Show>
      </section>

      <Show when={expandedEvent()}>
        <EventExpansion
          event={expandedEvent()!}
          onClose={handleCloseExpansion}
        />
      </Show>
    </div>
  );
}

export default Landing;
