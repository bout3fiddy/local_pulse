import { createResource, Show, createMemo, createSignal, onMount, onCleanup, createEffect } from 'solid-js';
import { fetchEvents } from '@/lib/api';
import type { EventsResponse, EventSummary } from '@/types/event';
import PosterGrid, { EmptyState, ErrorState } from '@/components/PosterGrid';
import EventExpansion from '@/components/EventExpansion';
import LoginModal from '@/components/LoginModal';
import UploadModal from '@/components/UploadModal';
import { useAuth } from '@/stores/auth';
import { createEventSlug, updateUrlHash, getUrlHash, findEventBySlug } from '@/utils/event';

function Landing() {
  const { user } = useAuth();
  const [expandedEvent, setExpandedEvent] = createSignal<EventSummary | null>(null);
  const [showLoginModal, setShowLoginModal] = createSignal(false);
  const [showUploadModal, setShowUploadModal] = createSignal(false);

  const [eventsData, { refetch }] = createResource(
    async (): Promise<EventsResponse> => {
      return await fetchEvents({ limit: 50 });
    }
  );

  const events = createMemo(() => eventsData()?.events ?? []);
  const isLoading = createMemo(() => eventsData.loading);
  const error = createMemo(() => eventsData.error);

  const openEventFromHash = (): void => {
    const hash = getUrlHash();
    if (!hash) return;
    
    const eventsList = events();
    if (eventsList.length === 0) return;
    
    const event = findEventBySlug(eventsList, hash);
    if (event) {
      setExpandedEvent(event);
    }
  };

  createEffect(() => {
    if (!eventsData.loading && events().length > 0) {
      openEventFromHash();
    }
  });

  const handleHashChange = (): void => {
    const hash = getUrlHash();
    if (!hash) {
      setExpandedEvent(null);
    } else {
      openEventFromHash();
    }
  };

  onMount(() => {
    window.addEventListener('hashchange', handleHashChange);
  });

  onCleanup(() => {
    window.removeEventListener('hashchange', handleHashChange);
  });

  const handleEventClick = (event: EventSummary): void => {
    setExpandedEvent(event);
    updateUrlHash(createEventSlug(event));
  };

  const handleCloseExpansion = (): void => {
    setExpandedEvent(null);
    updateUrlHash(null);
  };

  const scrollToEvents = () => {
    document.getElementById('events')?.scrollIntoView({ behavior: 'smooth' });
  };

  const handlePublishClick = () => {
    if (user()) {
      setShowUploadModal(true);
    } else {
      setShowLoginModal(true);
    }
  };

  const handleLoginSuccess = () => {
    setShowLoginModal(false);
    setShowUploadModal(true);
  };

  return (
    <div class="relative min-h-screen">
      <section class="relative w-full h-screen flex items-center justify-center overflow-hidden">
        <div class="hero-bg" />
        <div class="relative z-10 flex flex-col items-center text-center px-6 max-w-[800px]">
          <h1 class="hero-title">LOCAL PULSE</h1>
          <p class="font-mono text-fg-secondary mb-10 leading-relaxed text-base sm:text-lg max-w-[600px]">
            Discover underground events, hidden venues, and the pulse of your city's creative scene.
          </p>
          <div class="flex flex-col sm:flex-row gap-4">
            <button 
              type="button" 
              onClick={scrollToEvents}
              class="inline-flex items-center justify-center px-8 py-4 font-mono font-bold uppercase tracking-widest cursor-pointer transition-all duration-300 text-accent-cyan border-2 border-accent-cyan bg-transparent shadow-brutal glow-cyan hover:bg-accent-cyan hover:text-bg-primary hover:translate-x-0.5 hover:translate-y-0.5 hover:shadow-brutal-sm"
            >
              Explore Events
            </button>
            <button 
              type="button" 
              onClick={handlePublishClick}
              class="inline-flex items-center justify-center px-8 py-4 font-mono font-bold uppercase tracking-widest cursor-pointer transition-all duration-300 text-accent-yellow border-2 border-accent-yellow bg-transparent shadow-brutal hover:bg-accent-yellow hover:text-bg-primary hover:translate-x-0.5 hover:translate-y-0.5 hover:shadow-brutal-sm"
            >
              Publish Your Event
            </button>
          </div>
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

      <LoginModal open={showLoginModal()} onOpenChange={setShowLoginModal} />
      <UploadModal open={showUploadModal()} onOpenChange={setShowUploadModal} />
    </div>
  );
}

export default Landing;
