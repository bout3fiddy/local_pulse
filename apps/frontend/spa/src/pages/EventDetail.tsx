import { useParams } from '@solidjs/router';
import { createResource, Show, For, createMemo, lazy, Suspense } from 'solid-js';
import { A } from '@solidjs/router';
import { fetchEventDetail } from '@/lib/api';
import type { EventDetail as EventDetailType } from '@/types/event';
import { formatFullDate, formatTime } from '@/utils/date';
import { useImageLoader } from '@/hooks/useImageLoader';
import { CalendarIcon, ClockIcon, WarningIcon, TicketIcon, ExternalLinkIcon } from '@/components/icons';
import { VenueSection, PerformerCard, EventDetailSkeleton } from '@/components/event-detail';
import { StatusBadge, Button, Spinner, Skeleton } from '@/components/ui';

const PulseScriptRenderer = lazy(() => import('@/components/PulseScriptRenderer'));

function EventDetail() {
  const params = useParams<{ city?: string; slug?: string; posterId?: string }>();
  const image = useImageLoader();
  
  const posterId = createMemo(() => params.posterId ?? '');
  
  const [eventData, { refetch }] = createResource(posterId, async (id: string) => {
    if (!id) return null;
    return await fetchEventDetail(id);
  });

  const event = createMemo(() => eventData()?.event);
  const poster = createMemo(() => eventData()?.poster);
  const venue = createMemo(() => eventData()?.venue);
  const performers = createMemo(() => eventData()?.performers ?? []);
  const visionContext = createMemo(() => eventData()?.vision_context);
  const posterUrl = createMemo(() => eventData()?.poster_url ?? '');

  const formattedDate = createMemo(() => {
    const datetime = event()?.event_datetime;
    if (!datetime) return 'Date TBA';
    return formatFullDate(datetime);
  });

  const formattedTime = createMemo(() => {
    const datetime = event()?.event_datetime;
    if (!datetime) return null;
    return formatTime(datetime);
  });

  const eventType = createMemo(() => visionContext()?.event_type ?? null);

  return (
    <div class="max-w-6xl mx-auto px-4 py-8">
      <nav class="mb-6 text-sm font-mono">
        <A href="/" class="text-fg-tertiary hover:text-accent-primary transition-colors">
          ← Back to Events
        </A>
      </nav>

      <Show when={eventData.loading}>
        <EventDetailSkeleton />
      </Show>

      <Show when={eventData.error}>
        <div class="text-center py-16">
          <div class="w-20 h-20 mx-auto mb-6 rounded-full bg-accent-red/10 flex items-center justify-center">
            <WarningIcon class="w-10 h-10 text-accent-red" />
          </div>
          <h2 class="text-xl font-semibold text-fg-primary mb-2">Event Not Found</h2>
          <p class="text-fg-tertiary mb-4">{eventData.error?.message ?? 'Failed to load event'}</p>
          <Button variant="ghost" onClick={() => refetch()}>
            Try Again
          </Button>
        </div>
      </Show>

      <Show when={!eventData.loading && !eventData.error && eventData()}>
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-8">
          <div class="lg:col-span-2 space-y-8">
            <header>
              <Show when={eventType()}>
                <span class="inline-block px-3 py-1 mb-3 text-xs font-bold uppercase tracking-wider bg-accent-primary/10 text-accent-primary border border-accent-primary/20 rounded-sm">
                  {eventType()}
                </span>
              </Show>
              
              <h1 class="text-3xl lg:text-4xl font-bold text-fg-primary mb-4">
                {event()?.title}
              </h1>

              <div class="flex flex-wrap items-center gap-4 text-fg-secondary">
                <div class="flex items-center gap-2">
                  <CalendarIcon class="w-5 h-5 text-fg-tertiary" />
                  <span>{formattedDate()}</span>
                </div>
                <Show when={formattedTime()}>
                  <div class="flex items-center gap-2">
                    <ClockIcon class="w-5 h-5 text-fg-tertiary" />
                    <span>{formattedTime()}</span>
                  </div>
                </Show>
              </div>

              <div class="flex flex-wrap gap-2 mt-4">
                <Show when={event()?.is_cancelled}>
                  <StatusBadge label="Cancelled" color="red" />
                </Show>
                <Show when={event()?.is_sold_out}>
                  <StatusBadge label="Sold Out" color="amber" />
                </Show>
                <Show when={event()?.is_postponed}>
                  <StatusBadge label="Postponed" color="amber" />
                </Show>
                <Show when={event()?.is_recurring}>
                  <StatusBadge label="Recurring" color="purple" />
                </Show>
              </div>
            </header>

            <Show when={venue()}>
              <VenueSection venue={venue()!} />
            </Show>

            <Show when={poster()?.compiled_pulse_script}>
              <section class="bg-bg-secondary border border-border rounded-md p-6">
                <h2 class="text-lg font-semibold text-fg-primary mb-4">About This Event</h2>
                <Suspense fallback={<div class="animate-pulse h-32 bg-bg-tertiary rounded" />}>
                  <PulseScriptRenderer markdown={poster()!.compiled_pulse_script!} />
                </Suspense>
              </section>
            </Show>

            <Show when={performers().length > 0}>
              <section>
                <h2 class="text-lg font-semibold text-fg-primary mb-4">
                  {performers().length === 1 ? 'Artist' : 'Artists & Performers'}
                </h2>
                <div class="space-y-4">
                  <For each={performers()}>
                    {(performer) => <PerformerCard performer={performer} />}
                  </For>
                </div>
              </section>
            </Show>

            <div class="flex flex-wrap gap-4">
              <Show when={poster()?.ticketing_url}>
                <a
                  href={poster()!.ticketing_url!}
                  target="_blank"
                  rel="noopener noreferrer"
                  class="inline-flex items-center gap-2 px-6 py-3 bg-accent-primary text-bg-primary font-semibold rounded-md hover:bg-accent-primary/90 transition-colors"
                >
                  <TicketIcon class="w-5 h-5" />
                  Get Tickets
                </a>
              </Show>
              <Show when={event()?.event_page_url}>
                <a
                  href={event()!.event_page_url!}
                  target="_blank"
                  rel="noopener noreferrer"
                  class="inline-flex items-center gap-2 px-6 py-3 bg-bg-secondary border border-border text-fg-secondary font-semibold rounded-md hover:border-fg-tertiary hover:text-fg-primary transition-colors"
                >
                  <ExternalLinkIcon class="w-5 h-5" />
                  Event Website
                </a>
              </Show>
            </div>
          </div>

          <div class="lg:col-span-1">
            <div class="lg:sticky lg:top-8">
              <div class="relative aspect-poster bg-bg-secondary border border-border rounded-md overflow-hidden">
                <Show when={!image.error() && posterUrl()}>
                  <img
                    src={posterUrl()}
                    alt={event()?.title ?? 'Event poster'}
                    loading="lazy"
                    decoding="async"
                    onLoad={image.onLoad}
                    onError={image.onError}
                    class={`absolute inset-0 w-full h-full object-cover transition-opacity duration-300 ${image.loaded() ? 'opacity-100' : 'opacity-0'}`}
                  />
                </Show>
                
                <Show when={!image.loaded() && !image.error()}>
                  <div class="absolute inset-0 flex items-center justify-center">
                    <Spinner size="lg" />
                  </div>
                </Show>

                <Show when={image.error()}>
                  <div class="absolute inset-0 flex items-center justify-center">
                    <div class="text-center p-4">
                      <span class="text-4xl mb-4 block">🎪</span>
                      <p class="text-fg-tertiary text-sm">Poster unavailable</p>
                    </div>
                  </div>
                </Show>
              </div>
            </div>
          </div>
        </div>
      </Show>
    </div>
  );
}

export default EventDetail;
