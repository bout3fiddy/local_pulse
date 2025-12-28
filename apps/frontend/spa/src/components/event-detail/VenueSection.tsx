import { Show, For, createMemo } from 'solid-js';
import type { Entity } from '@/types/event';
import { LocationIcon, ExternalLinkIcon, StarIcon } from '@/components/icons';

interface VenueSectionProps {
  venue: Entity;
}

function VenueSection(props: VenueSectionProps) {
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
        
        <Show when={rating()}>
          <div class="flex items-center gap-2">
            <div class="flex items-center">
              <For each={Array.from({ length: 5 })}>
                {(_, i) => (
                  <StarIcon
                    class={`size-4 ${i() < Math.round(rating()!) ? 'text-accent-amber' : 'text-fg-tertiary/30'}`}
                    filled={i() < Math.round(rating()!)}
                  />
                )}
              </For>
            </div>
            <span class="text-fg-secondary text-sm">{rating()?.toFixed(1)}</span>
            <Show when={ratingCount()}>
              <span class="text-fg-tertiary text-sm">({ratingCount()} reviews)</span>
            </Show>
          </div>
        </Show>

        <Show when={address()}>
          <div class="flex items-start gap-2 text-fg-secondary">
            <LocationIcon class="size-5 text-fg-tertiary shrink-0 mt-0.5" />
            <span>{address()}</span>
          </div>
        </Show>

        <Show when={props.venue.description}>
          <p class="text-fg-secondary text-sm leading-relaxed">{props.venue.description}</p>
        </Show>

        <Show when={googlePlaces()?.website}>
          <a
            href={googlePlaces()!.website!}
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1 text-accent-primary hover:underline text-sm"
          >
            Visit Website
            <ExternalLinkIcon class="size-4" />
          </a>
        </Show>
      </div>
    </section>
  );
}

export default VenueSection;
