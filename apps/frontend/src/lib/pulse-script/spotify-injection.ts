import { renderSpotifyEmbed } from './embeds';
import type { Entity } from '@/types/event';

const SPOTIFY_ENTITY_PLACEHOLDER_PREFIX = 'Loading Spotify for';

export function normalizeToAnchorId(name: string): string {
  return name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}

export function getSpotifyUrl(performer: Entity): string | null {
  return performer.spotify?.url ?? performer.spotify?.external_urls?.spotify ?? null;
}

export function findEntityCardForPerformer(
  container: HTMLElement,
  performerName: string
): HTMLElement | null {
  const anchorId = normalizeToAnchorId(performerName);
  return container.querySelector(`#entity-${anchorId}`) as HTMLElement | null;
}

export function createSpotifyEmbedElement(spotifyUrl: string, performerName: string): HTMLElement | null {
  const html = renderSpotifyEmbed(spotifyUrl);
  if (!html) return null;

  const wrapper = document.createElement('div');
  wrapper.innerHTML = html;
  const embedContainer = wrapper.firstElementChild as HTMLElement | null;
  if (!embedContainer) return null;

  embedContainer.classList.add('expanded-spotify-embed--entity');
  const placeholder = embedContainer.querySelector('.spotify-embed-placeholder');
  if (placeholder) {
    placeholder.textContent = `${SPOTIFY_ENTITY_PLACEHOLDER_PREFIX} ${performerName}...`;
  }

  return embedContainer;
}

export interface InjectionResult {
  performerName: string;
  spotifyUrl: string | null;
  anchorId: string;
  entityCardFound: boolean;
  embedInjected: boolean;
  reason?: string;
}

export function injectSpotifyEmbeds(
  container: HTMLElement,
  performers: Entity[]
): InjectionResult[] {
  const results: InjectionResult[] = [];

  performers.forEach(performer => {
    const spotifyUrl = getSpotifyUrl(performer);
    const anchorId = normalizeToAnchorId(performer.name);

    const result: InjectionResult = {
      performerName: performer.name,
      spotifyUrl,
      anchorId,
      entityCardFound: false,
      embedInjected: false,
    };

    if (!spotifyUrl) {
      result.reason = 'no_spotify_url';
      results.push(result);
      return;
    }

    const entityCard = findEntityCardForPerformer(container, performer.name);
    if (!entityCard) {
      result.reason = 'entity_card_not_found';
      results.push(result);
      return;
    }

    result.entityCardFound = true;

    const existingEmbed = entityCard.querySelector('.expanded-spotify-embed');
    if (existingEmbed) {
      const hasWorkingIframe = !!existingEmbed.querySelector('iframe');
      if (hasWorkingIframe) {
        result.reason = 'embed_already_exists';
        result.embedInjected = true;
        results.push(result);
        return;
      }
      existingEmbed.remove();
    }

    const embedElement = createSpotifyEmbedElement(spotifyUrl, performer.name);
    if (!embedElement) {
      result.reason = 'invalid_spotify_url';
      results.push(result);
      return;
    }

    entityCard.appendChild(embedElement);
    result.embedInjected = true;
    results.push(result);
  });

  return results;
}

export function getAllEntityCardIds(container: HTMLElement): string[] {
  const cards = container.querySelectorAll('[id^="entity-"]');
  return Array.from(cards).map(card => card.id);
}
