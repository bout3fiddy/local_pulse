import { describe, it, expect, beforeEach } from 'vitest';
import {
  normalizeToAnchorId,
  getSpotifyUrl,
  findEntityCardForPerformer,
  createSpotifyEmbedElement,
  injectSpotifyEmbeds,
  getAllEntityCardIds,
} from './spotify-injection';
import { renderDocument } from './interpreter';
import type { Entity } from '@/types/event';

describe('spotify-injection', () => {
  describe('normalizeToAnchorId', () => {
    it('converts name to lowercase', () => {
      expect(normalizeToAnchorId('BLONDE REDHEAD')).toBe('blonde-redhead');
    });

    it('replaces spaces with hyphens', () => {
      expect(normalizeToAnchorId('Blonde Redhead')).toBe('blonde-redhead');
    });

    it('removes special characters', () => {
      expect(normalizeToAnchorId("DJ Shredley's Beats!")).toBe('dj-shredley-s-beats');
    });

    it('collapses multiple non-alphanumeric chars to single hyphen', () => {
      expect(normalizeToAnchorId('Birth   of   Manuel')).toBe('birth-of-manuel');
    });

    it('removes leading and trailing hyphens', () => {
      expect(normalizeToAnchorId('---Test Artist---')).toBe('test-artist');
    });

    it('handles names with numbers', () => {
      expect(normalizeToAnchorId('Artist 23')).toBe('artist-23');
    });

    it('handles accented characters by removing them', () => {
      expect(normalizeToAnchorId('Björk')).toBe('bj-rk');
    });
  });

  describe('getSpotifyUrl', () => {
    it('returns url from spotify.url', () => {
      const performer: Entity = {
        entity_id: '1',
        name: 'Test',
        entity_type: 'performer',
        confidence: 1,
        is_musical: true,
        description: null,
        event_role: null,
        social_media: null,
        google_places: null,
        spotify: { url: 'https://open.spotify.com/artist/123' },
        soundcloud: null,
        google_kg: null,
        enriched_at: null,
      };
      expect(getSpotifyUrl(performer)).toBe('https://open.spotify.com/artist/123');
    });

    it('returns url from spotify.external_urls.spotify as fallback', () => {
      const performer: Entity = {
        entity_id: '1',
        name: 'Test',
        entity_type: 'performer',
        confidence: 1,
        is_musical: true,
        description: null,
        event_role: null,
        social_media: null,
        google_places: null,
        spotify: { external_urls: { spotify: 'https://open.spotify.com/artist/456' } },
        soundcloud: null,
        google_kg: null,
        enriched_at: null,
      };
      expect(getSpotifyUrl(performer)).toBe('https://open.spotify.com/artist/456');
    });

    it('prefers spotify.url over external_urls.spotify', () => {
      const performer: Entity = {
        entity_id: '1',
        name: 'Test',
        entity_type: 'performer',
        confidence: 1,
        is_musical: true,
        description: null,
        event_role: null,
        social_media: null,
        google_places: null,
        spotify: {
          url: 'https://open.spotify.com/artist/primary',
          external_urls: { spotify: 'https://open.spotify.com/artist/fallback' },
        },
        soundcloud: null,
        google_kg: null,
        enriched_at: null,
      };
      expect(getSpotifyUrl(performer)).toBe('https://open.spotify.com/artist/primary');
    });

    it('returns null when no spotify data', () => {
      const performer: Entity = {
        entity_id: '1',
        name: 'Test',
        entity_type: 'performer',
        confidence: 1,
        is_musical: true,
        description: null,
        event_role: null,
        social_media: null,
        google_places: null,
        spotify: null,
        soundcloud: null,
        google_kg: null,
        enriched_at: null,
      };
      expect(getSpotifyUrl(performer)).toBeNull();
    });

    it('returns null when spotify object exists but has no urls', () => {
      const performer: Entity = {
        entity_id: '1',
        name: 'Test',
        entity_type: 'performer',
        confidence: 1,
        is_musical: true,
        description: null,
        event_role: null,
        social_media: null,
        google_places: null,
        spotify: { genres: ['rock'] },
        soundcloud: null,
        google_kg: null,
        enriched_at: null,
      };
      expect(getSpotifyUrl(performer)).toBeNull();
    });
  });

  describe('findEntityCardForPerformer', () => {
    let container: HTMLElement;

    beforeEach(() => {
      container = document.createElement('div');
    });

    it('finds entity card by normalized name', () => {
      container.innerHTML = '<div id="entity-blonde-redhead" class="entity-card">Blonde Redhead</div>';
      const card = findEntityCardForPerformer(container, 'Blonde Redhead');
      expect(card).not.toBeNull();
      expect(card?.id).toBe('entity-blonde-redhead');
    });

    it('handles names with special characters', () => {
      container.innerHTML = '<div id="entity-dj-shredley" class="entity-card">DJ Shredley</div>';
      const card = findEntityCardForPerformer(container, "DJ Shredley's");
      expect(card).toBeNull();
    });

    it('returns null when card not found', () => {
      container.innerHTML = '<div id="entity-other-artist" class="entity-card">Other Artist</div>';
      const card = findEntityCardForPerformer(container, 'Blonde Redhead');
      expect(card).toBeNull();
    });

    it('is case insensitive', () => {
      container.innerHTML = '<div id="entity-test-artist" class="entity-card">Test Artist</div>';
      const card = findEntityCardForPerformer(container, 'TEST ARTIST');
      expect(card).not.toBeNull();
    });
  });

  describe('createSpotifyEmbedElement', () => {
    it('creates embed element with correct structure', () => {
      const element = createSpotifyEmbedElement(
        'https://open.spotify.com/artist/abc123',
        'Test Artist'
      );
      expect(element).not.toBeNull();
      expect(element?.classList.contains('expanded-spotify-embed')).toBe(true);
      expect(element?.classList.contains('expanded-spotify-embed--deferred')).toBe(true);
      expect(element?.classList.contains('expanded-spotify-embed--entity')).toBe(true);

      const iframe = element?.querySelector('iframe');
      expect(iframe).toBeNull();

      const placeholder = element?.querySelector('.spotify-embed-placeholder');
      expect(placeholder).not.toBeNull();
      expect(placeholder?.textContent).toContain('Test Artist');
      expect(element?.getAttribute('data-embed-url')).toBe(
        'https://open.spotify.com/embed/artist/abc123?utm_source=generator&theme=0'
      );
    });

    it('returns null for invalid spotify URL', () => {
      const element = createSpotifyEmbedElement('https://example.com/not-spotify', 'Test');
      expect(element).toBeNull();
    });

    it('handles track URLs', () => {
      const element = createSpotifyEmbedElement(
        'https://open.spotify.com/track/xyz789',
        'Test Track'
      );
      expect(element).not.toBeNull();
      expect(element?.getAttribute('data-embed-url')).toContain('/embed/track/xyz789');
    });

    it('handles album URLs', () => {
      const element = createSpotifyEmbedElement(
        'https://open.spotify.com/album/album123',
        'Test Album'
      );
      expect(element).not.toBeNull();
      expect(element?.getAttribute('data-embed-url')).toContain('/embed/album/album123');
    });
  });

  describe('injectSpotifyEmbeds', () => {
    let container: HTMLElement;

    beforeEach(() => {
      container = document.createElement('div');
    });

    const createPerformer = (name: string, spotifyUrl: string | null): Entity => ({
      entity_id: name,
      name,
      entity_type: 'performer',
      confidence: 1,
      is_musical: true,
      description: null,
      event_role: null,
      social_media: null,
      google_places: null,
      spotify: spotifyUrl ? { url: spotifyUrl } : null,
      soundcloud: null,
      google_kg: null,
      enriched_at: null,
    });

    it('injects embeds for all performers with matching entity cards', () => {
      container.innerHTML = `
        <div id="entity-artist-one" class="entity-card">Artist One</div>
        <div id="entity-artist-two" class="entity-card">Artist Two</div>
      `;

      const performers = [
        createPerformer('Artist One', 'https://open.spotify.com/artist/111'),
        createPerformer('Artist Two', 'https://open.spotify.com/artist/222'),
      ];

      const results = injectSpotifyEmbeds(container, performers);

      expect(results.length).toBe(2);
      expect(results.every(r => r.embedInjected)).toBe(true);

      const embeds = container.querySelectorAll('.expanded-spotify-embed');
      expect(embeds.length).toBe(2);
      expect(container.querySelectorAll('.spotify-embed-placeholder').length).toBe(2);
    });

    it('reports performers without spotify URLs', () => {
      container.innerHTML = '<div id="entity-artist-one" class="entity-card">Artist One</div>';

      const performers = [createPerformer('Artist One', null)];
      const results = injectSpotifyEmbeds(container, performers);

      expect(results[0].embedInjected).toBe(false);
      expect(results[0].reason).toBe('no_spotify_url');
    });

    it('reports performers without matching entity cards', () => {
      container.innerHTML = '<div id="entity-other" class="entity-card">Other</div>';

      const performers = [createPerformer('Blonde Redhead', 'https://open.spotify.com/artist/123')];
      const results = injectSpotifyEmbeds(container, performers);

      expect(results[0].embedInjected).toBe(false);
      expect(results[0].entityCardFound).toBe(false);
      expect(results[0].reason).toBe('entity_card_not_found');
    });

    it('does not duplicate embeds when iframe already exists', () => {
      container.innerHTML = `
        <div id="entity-artist-one" class="entity-card">
          Artist One
          <div class="expanded-spotify-embed">
            <iframe src="https://open.spotify.com/embed/artist/existing"></iframe>
          </div>
        </div>
      `;

      const performers = [createPerformer('Artist One', 'https://open.spotify.com/artist/111')];
      const results = injectSpotifyEmbeds(container, performers);

      expect(results[0].embedInjected).toBe(true);
      expect(results[0].reason).toBe('embed_already_exists');

      const embeds = container.querySelectorAll('.expanded-spotify-embed');
      expect(embeds.length).toBe(1);
      expect(embeds[0].querySelector('iframe')?.getAttribute('src')).toBe('https://open.spotify.com/embed/artist/existing');
    });

    it('replaces empty embed containers (no iframe) with working embeds', () => {
      container.innerHTML = `
        <div id="entity-artist-one" class="entity-card">
          Artist One
          <div class="expanded-spotify-embed"></div>
        </div>
      `;

      const performers = [createPerformer('Artist One', 'https://open.spotify.com/artist/111')];
      const results = injectSpotifyEmbeds(container, performers);

      expect(results[0].embedInjected).toBe(true);
      expect(results[0].reason).toBeUndefined();

      const embeds = container.querySelectorAll('.expanded-spotify-embed');
      expect(embeds.length).toBe(1);
      expect(embeds[0].querySelector('iframe')).toBeNull();
      expect(embeds[0].querySelector('.spotify-embed-placeholder')).toBeTruthy();
    });

    it('handles mixed scenario - some matches, some not', () => {
      container.innerHTML = `
        <div id="entity-artist-one" class="entity-card">Artist One</div>
        <div id="entity-artist-three" class="entity-card">Artist Three</div>
      `;

      const performers = [
        createPerformer('Artist One', 'https://open.spotify.com/artist/111'),
        createPerformer('Artist Two', 'https://open.spotify.com/artist/222'),
        createPerformer('Artist Three', null),
      ];

      const results = injectSpotifyEmbeds(container, performers);

      expect(results[0].embedInjected).toBe(true);
      expect(results[1].entityCardFound).toBe(false);
      expect(results[2].reason).toBe('no_spotify_url');

      const embeds = container.querySelectorAll('.expanded-spotify-embed');
      expect(embeds.length).toBe(1);
    });

    it('returns correct anchorId for debugging', () => {
      container.innerHTML = '<div id="entity-blonde-redhead" class="entity-card">Blonde Redhead</div>';

      const performers = [createPerformer('Blonde Redhead', 'https://open.spotify.com/artist/123')];
      const results = injectSpotifyEmbeds(container, performers);

      expect(results[0].anchorId).toBe('blonde-redhead');
    });
  });

  describe('getAllEntityCardIds', () => {
    it('returns all entity card IDs', () => {
      const container = document.createElement('div');
      container.innerHTML = `
        <div id="entity-artist-one" class="entity-card">Artist One</div>
        <div id="entity-artist-two" class="entity-card">Artist Two</div>
        <div id="other-element">Not an entity</div>
      `;

      const ids = getAllEntityCardIds(container);
      expect(ids).toEqual(['entity-artist-one', 'entity-artist-two']);
    });

    it('returns empty array when no entity cards', () => {
      const container = document.createElement('div');
      container.innerHTML = '<div>No entities here</div>';

      const ids = getAllEntityCardIds(container);
      expect(ids).toEqual([]);
    });
  });

  describe('integration with renderDocument', () => {
    const createPerformer = (name: string, spotifyUrl: string | null): Entity => ({
      entity_id: name,
      name,
      entity_type: 'performer',
      confidence: 1,
      is_musical: true,
      description: null,
      event_role: null,
      social_media: null,
      google_places: null,
      spotify: spotifyUrl ? { url: spotifyUrl } : null,
      soundcloud: null,
      google_kg: null,
      enriched_at: null,
    });

    it('matches entity cards when markdown heading matches performer name exactly', () => {
      const markdown = `
# Test Event

Some description.

=== ENTITY: Blonde Redhead ===

# Blonde Redhead

**Type:** Performer
**Origin:** New York, US

A noise pop band from NYC.
      `.trim();

      const container = document.createElement('div');
      container.innerHTML = renderDocument(markdown);

      const entityIds = getAllEntityCardIds(container);
      expect(entityIds).toContain('entity-blonde-redhead');

      const performers = [
        createPerformer('Blonde Redhead', 'https://open.spotify.com/artist/123'),
      ];

      const results = injectSpotifyEmbeds(container, performers);
      expect(results[0].entityCardFound).toBe(true);
      expect(results[0].embedInjected).toBe(true);
    });

    it('matches when marker name equals performer name (even if heading differs)', () => {
      // Entity card ID comes from marker name, not heading
      // Marker: "Blonde Redhead" -> anchor ID "entity-blonde-redhead"
      // Heading: "Blonde Redhead (US)" -> used for display only
      const markdown = `
# Test Event

=== ENTITY: Blonde Redhead ===

# Blonde Redhead (US)

**Type:** Performer

A noise pop band.
      `.trim();

      const container = document.createElement('div');
      container.innerHTML = renderDocument(markdown);

      const entityIds = getAllEntityCardIds(container);
      // Entity card ID comes from marker name "Blonde Redhead" (not heading)
      expect(entityIds).toContain('entity-blonde-redhead');

      const performers = [
        createPerformer('Blonde Redhead', 'https://open.spotify.com/artist/123'),
      ];

      const results = injectSpotifyEmbeds(container, performers);

      // Now works: marker name matches performer name
      expect(results[0].anchorId).toBe('blonde-redhead');
      expect(results[0].entityCardFound).toBe(true);
      expect(results[0].embedInjected).toBe(true);
    });

    it('FAILS when entity marker name differs from markdown heading', () => {
      // Another variation: marker says one thing, heading says another
      const markdown = `
# Test Event

=== ENTITY: Birth of Manuel ===

# Birth Of Manuel

**Type:** Performer

Electronic artist.
      `.trim();

      const container = document.createElement('div');
      container.innerHTML = renderDocument(markdown);

      const entityIds = getAllEntityCardIds(container);
      // Uses heading "Birth Of Manuel" (capital O)
      expect(entityIds).toContain('entity-birth-of-manuel');

      const performers = [
        // API might have different capitalization stored
        createPerformer('Birth of Manuel', 'https://open.spotify.com/artist/456'),
      ];

      const results = injectSpotifyEmbeds(container, performers);

      // This actually works because normalization lowercases everything
      // "Birth of Manuel" -> "birth-of-manuel"
      // "Birth Of Manuel" -> "birth-of-manuel"
      expect(results[0].entityCardFound).toBe(true);
    });
  });
});
