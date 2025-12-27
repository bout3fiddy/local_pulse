import { useParams } from '@solidjs/router';
import { createResource, createSignal, Show, For, createMemo, lazy, Suspense } from 'solid-js';
import { A } from '@solidjs/router';
import { fetchEventDetail } from '@/lib/api';
import type { EventDetail as EventDetailType, Entity } from '@/types/event';

const PulseScriptRenderer = lazy(() => import('@/components/PulseScriptRenderer'));

function EventDetail() {
  const params = useParams<{ city?: string; slug?: string; posterId?: string }>();
  
  const posterId = createMemo(() => params.posterId ?? '');
  
  const [eventData, { refetch }] = createResource(posterId, async (id: string) => {
    if (!id) return null;
    return await fetchEventDetail(id);
  });

  const [imageLoaded, setImageLoaded] = createSignal(false);
  const [imageError, setImageError] = createSignal(false);

  const event = createMemo(() => eventData()?.event);
  const poster = createMemo(() => eventData()?.poster);
  const venue = createMemo(() => eventData()?.venue);
  const performers = createMemo(() => eventData()?.performers ?? []);
  const visionContext = createMemo(() => eventData()?.vision_context);
  const posterUrl = createMemo(() => eventData()?.poster_url ?? '');

  const formattedDate = createMemo(() => {
    const datetime = event()?.event_datetime;
    if (!datetime) return 'Date TBA';
    
    const date = new Date(datetime);
    return date.toLocaleDateString('en-US', {
      weekday: 'long',
      year: 'numeric',
      month: 'long',
      day: 'numeric',
    });
  });

  const formattedTime = createMemo(() => {
    const datetime = event()?.event_datetime;
    if (!datetime) return null;
    
    const date = new Date(datetime);
    return date.toLocaleTimeString('en-US', {
      hour: 'numeric',
      minute: '2-digit',
    });
  });

  const eventType = createMemo(() => visionContext()?.event_type ?? null);

  return (
    <div class="max-w-6xl mx-auto px-4 py-8">
      {/* Breadcrumb */}
      <nav class="mb-6 text-sm font-mono">
        <A href="/" class="text-fg-tertiary hover:text-accent-primary transition-colors">
          ← Back to Events
        </A>
      </nav>

      {/* Loading state */}
      <Show when={eventData.loading}>
        <EventDetailSkeleton />
      </Show>

      {/* Error state */}
      <Show when={eventData.error}>
        <div class="text-center py-16">
          <div class="w-20 h-20 mx-auto mb-6 rounded-full bg-accent-red/10 flex items-center justify-center">
            <svg class="w-10 h-10 text-accent-red" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
            </svg>
          </div>
          <h2 class="text-xl font-semibold text-fg-primary mb-2">Event Not Found</h2>
          <p class="text-fg-tertiary mb-4">{eventData.error?.message ?? 'Failed to load event'}</p>
          <button type="button" onClick={() => refetch()} class="px-4 py-2 bg-bg-secondary border border-border rounded-md text-fg-secondary hover:border-fg-tertiary transition-colors">
            Try Again
          </button>
        </div>
      </Show>

      {/* Event content */}
      <Show when={!eventData.loading && !eventData.error && eventData()}>
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* Left column - Event info */}
          <div class="lg:col-span-2 space-y-8">
            {/* Header */}
            <header>
              <Show when={eventType()}>
                <span class="inline-block px-3 py-1 mb-3 text-xs font-bold uppercase tracking-wider bg-accent-primary/10 text-accent-primary border border-accent-primary/20 rounded-sm">
                  {eventType()}
                </span>
              </Show>
              
              <h1 class="text-3xl lg:text-4xl font-bold text-fg-primary mb-4">
                {event()?.title}
              </h1>

              {/* Date & Time */}
              <div class="flex flex-wrap items-center gap-4 text-fg-secondary">
                <div class="flex items-center gap-2">
                  <svg class="w-5 h-5 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                  </svg>
                  <span>{formattedDate()}</span>
                </div>
                <Show when={formattedTime()}>
                  <div class="flex items-center gap-2">
                    <svg class="w-5 h-5 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    <span>{formattedTime()}</span>
                  </div>
                </Show>
              </div>

              {/* Status badges */}
              <div class="flex flex-wrap gap-2 mt-4">
                <Show when={event()?.is_cancelled}>
                  <span class="px-2 py-1 text-xs font-bold uppercase bg-accent-red/10 text-accent-red border border-accent-red/20 rounded-sm">
                    Cancelled
                  </span>
                </Show>
                <Show when={event()?.is_sold_out}>
                  <span class="px-2 py-1 text-xs font-bold uppercase bg-accent-amber/10 text-accent-amber border border-accent-amber/20 rounded-sm">
                    Sold Out
                  </span>
                </Show>
                <Show when={event()?.is_postponed}>
                  <span class="px-2 py-1 text-xs font-bold uppercase bg-accent-amber/10 text-accent-amber border border-accent-amber/20 rounded-sm">
                    Postponed
                  </span>
                </Show>
                <Show when={event()?.is_recurring}>
                  <span class="px-2 py-1 text-xs font-bold uppercase bg-palette-purple/10 text-palette-purple border border-palette-purple/20 rounded-sm">
                    Recurring
                  </span>
                </Show>
              </div>
            </header>

            {/* Venue Section */}
            <Show when={venue()}>
              <VenueSection venue={venue()!} />
            </Show>

            {/* Pulse Script / Event Description */}
            <Show when={poster()?.compiled_pulse_script}>
              <section class="bg-bg-secondary border border-border rounded-md p-6">
                <h2 class="text-lg font-semibold text-fg-primary mb-4">About This Event</h2>
                <Suspense fallback={<div class="animate-pulse h-32 bg-bg-tertiary rounded" />}>
                  <PulseScriptRenderer markdown={poster()!.compiled_pulse_script!} />
                </Suspense>
              </section>
            </Show>

            {/* Performers Section */}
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

            {/* Action buttons */}
            <div class="flex flex-wrap gap-4">
              <Show when={poster()?.ticketing_url}>
                <a
                  href={poster()!.ticketing_url!}
                  target="_blank"
                  rel="noopener noreferrer"
                  class="inline-flex items-center gap-2 px-6 py-3 bg-accent-primary text-bg-primary font-semibold rounded-md hover:bg-accent-primary/90 transition-colors"
                >
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 5v2m0 4v2m0 4v2M5 5a2 2 0 00-2 2v3a2 2 0 110 4v3a2 2 0 002 2h14a2 2 0 002-2v-3a2 2 0 110-4V7a2 2 0 00-2-2H5z" />
                  </svg>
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
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
                  </svg>
                  Event Website
                </a>
              </Show>
            </div>
          </div>

          {/* Right column - Poster image */}
          <div class="lg:col-span-1">
            <div class="lg:sticky lg:top-8">
              <div class="relative aspect-poster bg-bg-secondary border border-border rounded-md overflow-hidden">
                <Show when={!imageError() && posterUrl()}>
                  <img
                    src={posterUrl()}
                    alt={event()?.title ?? 'Event poster'}
                    loading="lazy"
                    decoding="async"
                    onLoad={() => setImageLoaded(true)}
                    onError={() => setImageError(true)}
                    class={`absolute inset-0 w-full h-full object-cover transition-opacity duration-300 ${imageLoaded() ? 'opacity-100' : 'opacity-0'}`}
                  />
                </Show>
                
                {/* Loading spinner */}
                <Show when={!imageLoaded() && !imageError()}>
                  <div class="absolute inset-0 flex items-center justify-center">
                    <div class="w-10 h-10 border-2 border-fg-tertiary border-t-accent-primary rounded-full animate-spin" />
                  </div>
                </Show>

                {/* Error fallback */}
                <Show when={imageError()}>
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

function VenueSection(props: { venue: Entity }) {
  const googlePlaces = () => props.venue.google_places;
  
  const address = createMemo(() => {
    const gp = googlePlaces();
    return gp?.formatted_address ?? gp?.city ?? null;
  });

  const rating = createMemo(() => googlePlaces()?.rating ?? null);
  const ratingCount = createMemo(() => googlePlaces()?.user_ratings_total ?? null);

  return (
    <section class="bg-bg-secondary border border-border rounded-md p-6">
      <h2 class="text-lg font-semibold text-fg-primary mb-4">Venue</h2>
      
      <div class="space-y-3">
        <h3 class="text-xl font-bold text-fg-primary">{props.venue.name}</h3>
        
        {/* Rating */}
        <Show when={rating()}>
          <div class="flex items-center gap-2">
            <div class="flex items-center">
              <For each={Array.from({ length: 5 })}>
                {(_, i) => (
                  <svg
                    class={`w-4 h-4 ${i() < Math.round(rating()!) ? 'text-accent-amber' : 'text-fg-tertiary/30'}`}
                    fill="currentColor"
                    viewBox="0 0 20 20"
                  >
                    <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                  </svg>
                )}
              </For>
            </div>
            <span class="text-fg-secondary text-sm">{rating()?.toFixed(1)}</span>
            <Show when={ratingCount()}>
              <span class="text-fg-tertiary text-sm">({ratingCount()} reviews)</span>
            </Show>
          </div>
        </Show>

        {/* Address */}
        <Show when={address()}>
          <div class="flex items-start gap-2 text-fg-secondary">
            <svg class="w-5 h-5 text-fg-tertiary shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
            </svg>
            <span>{address()}</span>
          </div>
        </Show>

        {/* Description */}
        <Show when={props.venue.description}>
          <p class="text-fg-secondary text-sm leading-relaxed">{props.venue.description}</p>
        </Show>

        {/* Website link */}
        <Show when={googlePlaces()?.website}>
          <a
            href={googlePlaces()!.website!}
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1 text-accent-primary hover:underline text-sm"
          >
            Visit Website
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
            </svg>
          </a>
        </Show>
      </div>
    </section>
  );
}

function PerformerCard(props: { performer: Entity }) {
  const spotify = () => props.performer.spotify;
  const socialMedia = () => props.performer.social_media;

  const genres = createMemo(() => spotify()?.genres?.slice(0, 4) ?? []);
  
  const spotifyUrl = createMemo(() => {
    const s = spotify();
    return s?.external_urls?.spotify ?? null;
  });

  return (
    <div class="bg-bg-secondary border border-border rounded-md p-4">
      <div class="flex items-start gap-4">
        {/* Performer image placeholder */}
        <div class="w-16 h-16 shrink-0 bg-bg-tertiary rounded-full flex items-center justify-center">
          <Show
            when={spotify()?.images?.[0]?.url}
            fallback={
              <svg class="w-8 h-8 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
              </svg>
            }
          >
            <img
              src={spotify()!.images![0].url}
              alt={props.performer.name}
              class="w-16 h-16 rounded-full object-cover"
            />
          </Show>
        </div>

        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2 mb-1">
            <h3 class="font-semibold text-fg-primary truncate">{props.performer.name}</h3>
            <Show when={props.performer.entity_type}>
              <span class="shrink-0 px-2 py-0.5 text-2xs uppercase tracking-wider bg-bg-tertiary text-fg-tertiary rounded">
                {props.performer.entity_type.replace(/_/g, ' ')}
              </span>
            </Show>
          </div>

          {/* Role */}
          <Show when={props.performer.event_role}>
            <p class="text-sm text-fg-tertiary mb-2">{props.performer.event_role}</p>
          </Show>

          {/* Genres */}
          <Show when={genres().length > 0}>
            <div class="flex flex-wrap gap-1 mb-2">
              <For each={genres()}>
                {(genre) => (
                  <span class="px-2 py-0.5 text-2xs bg-palette-purple/10 text-palette-purple rounded">
                    {genre}
                  </span>
                )}
              </For>
            </div>
          </Show>

          {/* Description */}
          <Show when={props.performer.description}>
            <p class="text-sm text-fg-secondary line-clamp-2 mb-2">{props.performer.description}</p>
          </Show>

          {/* Social links */}
          <div class="flex items-center gap-3">
            <Show when={spotifyUrl()}>
              <a href={spotifyUrl()!} target="_blank" rel="noopener noreferrer" class="text-fg-tertiary hover:text-palette-green transition-colors" aria-label="Spotify">
                <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.179-.899-.539-.12-.421.18-.78.54-.9 4.56-1.021 8.52-.6 11.64 1.32.42.18.479.659.301 1.02zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/>
                </svg>
              </a>
            </Show>
            <Show when={socialMedia()?.instagram}>
              <a href={socialMedia()!.instagram} target="_blank" rel="noopener noreferrer" class="text-fg-tertiary hover:text-palette-pink transition-colors" aria-label="Instagram">
                <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zm0-2.163c-3.259 0-3.667.014-4.947.072-4.358.2-6.78 2.618-6.98 6.98-.059 1.281-.073 1.689-.073 4.948 0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98 1.281.058 1.689.072 4.948.072 3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98-1.281-.059-1.69-.073-4.949-.073zm0 5.838c-3.403 0-6.162 2.759-6.162 6.162s2.759 6.163 6.162 6.163 6.162-2.759 6.162-6.163c0-3.403-2.759-6.162-6.162-6.162zm0 10.162c-2.209 0-4-1.79-4-4 0-2.209 1.791-4 4-4s4 1.791 4 4c0 2.21-1.791 4-4 4zm6.406-11.845c-.796 0-1.441.645-1.441 1.44s.645 1.44 1.441 1.44c.795 0 1.439-.645 1.439-1.44s-.644-1.44-1.439-1.44z"/>
                </svg>
              </a>
            </Show>
            <Show when={socialMedia()?.facebook}>
              <a href={socialMedia()!.facebook} target="_blank" rel="noopener noreferrer" class="text-fg-tertiary hover:text-palette-blue transition-colors" aria-label="Facebook">
                <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
                </svg>
              </a>
            </Show>
            <Show when={socialMedia()?.youtube}>
              <a href={socialMedia()!.youtube} target="_blank" rel="noopener noreferrer" class="text-fg-tertiary hover:text-accent-red transition-colors" aria-label="YouTube">
                <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
                </svg>
              </a>
            </Show>
          </div>
        </div>
      </div>
    </div>
  );
}

function EventDetailSkeleton() {
  return (
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-8 animate-pulse">
      {/* Left column skeleton */}
      <div class="lg:col-span-2 space-y-8">
        <div>
          <div class="h-6 w-24 bg-bg-tertiary rounded mb-3" />
          <div class="h-10 w-3/4 bg-bg-tertiary rounded mb-4" />
          <div class="h-5 w-1/2 bg-bg-tertiary rounded" />
        </div>
        
        <div class="bg-bg-secondary border border-border rounded-md p-6">
          <div class="h-6 w-20 bg-bg-tertiary rounded mb-4" />
          <div class="h-6 w-48 bg-bg-tertiary rounded mb-2" />
          <div class="h-4 w-full bg-bg-tertiary rounded" />
        </div>

        <div>
          <div class="h-6 w-32 bg-bg-tertiary rounded mb-4" />
          <div class="space-y-4">
            <div class="bg-bg-secondary border border-border rounded-md p-4 h-24" />
            <div class="bg-bg-secondary border border-border rounded-md p-4 h-24" />
          </div>
        </div>
      </div>

      {/* Right column skeleton */}
      <div class="lg:col-span-1">
        <div class="aspect-poster bg-bg-tertiary rounded-md" />
      </div>
    </div>
  );
}

export default EventDetail;
