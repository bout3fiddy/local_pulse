import { Show, For, createMemo } from 'solid-js';
import type { Entity } from '@/types/event';
import { UserIcon, SpotifyIcon, InstagramIcon, FacebookIcon, YouTubeIcon } from '@/components/icons';

interface PerformerCardProps {
  performer: Entity;
}

function PerformerCard(props: PerformerCardProps) {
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
        <div class="size-16 shrink-0 bg-bg-tertiary rounded-full flex items-center justify-center">
          <Show
            when={spotify()?.images?.[0]?.url}
            fallback={<UserIcon class="size-8 text-fg-tertiary" />}
          >
            <img
              src={spotify()!.images![0].url}
              alt={props.performer.name}
              class="size-16 rounded-full object-cover"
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

          <Show when={props.performer.event_role}>
            <p class="text-sm text-fg-tertiary mb-2">{props.performer.event_role}</p>
          </Show>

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

          <Show when={props.performer.description}>
            <p class="text-sm text-fg-secondary line-clamp-2 mb-2">{props.performer.description}</p>
          </Show>

          <div class="flex items-center gap-3">
            <Show when={spotifyUrl()}>
              <a href={spotifyUrl()!} target="_blank" rel="noopener noreferrer" class="text-fg-tertiary hover:text-palette-green transition-colors" aria-label="Spotify">
                <SpotifyIcon class="size-5" />
              </a>
            </Show>
            <Show when={socialMedia()?.instagram}>
              <a href={socialMedia()!.instagram} target="_blank" rel="noopener noreferrer" class="text-fg-tertiary hover:text-palette-pink transition-colors" aria-label="Instagram">
                <InstagramIcon class="size-5" />
              </a>
            </Show>
            <Show when={socialMedia()?.facebook}>
              <a href={socialMedia()!.facebook} target="_blank" rel="noopener noreferrer" class="text-fg-tertiary hover:text-palette-blue transition-colors" aria-label="Facebook">
                <FacebookIcon class="size-5" />
              </a>
            </Show>
            <Show when={socialMedia()?.youtube}>
              <a href={socialMedia()!.youtube} target="_blank" rel="noopener noreferrer" class="text-fg-tertiary hover:text-accent-red transition-colors" aria-label="YouTube">
                <YouTubeIcon class="size-5" />
              </a>
            </Show>
          </div>
        </div>
      </div>
    </div>
  );
}

export default PerformerCard;
