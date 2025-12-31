import { buildSpotifyEmbedUrl } from './embeds';
import { escapeHtml } from './utils';
import type { Entity } from '@/types/event';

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
  const embedUrl = buildSpotifyEmbedUrl(spotifyUrl, '0');
  if (!embedUrl) return null;

  const embedContainer = document.createElement('div');
  embedContainer.className = 'expanded-spotify-embed';
  // Escape both embedUrl and performerName to prevent XSS via attribute injection
  embedContainer.innerHTML = `
    <iframe
      src="${escapeHtml(embedUrl)}"
      width="100%"
      height="152"
      frameborder="0"
      allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
      loading="lazy"
      title="Spotify - ${escapeHtml(performerName)}"
    ></iframe>
  `.trim();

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
