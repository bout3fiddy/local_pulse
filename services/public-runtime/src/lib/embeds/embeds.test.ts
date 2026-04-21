import { describe, expect, it } from 'vitest';
import type { EventDetail } from '@localpulse/api-contracts';
import { extractEmbedUrls, mergeEmbedsForSave } from './embeds';

/**
 * These tests cover frontend-specific embed orchestration — how the
 * EventDetail shape is projected into the About section's single-slot
 * render, and how the save-merge preserves hidden per-performer entries.
 *
 * Per-provider URL shape / iframe-builder / priority tests live in
 * `libs/api-contracts/tests/embed-registry.test.ts`.
 */

function stubDetail(
  overrides: { embed_urls?: EventDetail['event']['embed_urls'] } = {},
): EventDetail {
  return {
    event: { embed_urls: overrides.embed_urls ?? null },
    poster: {} as EventDetail['poster'],
    poster_url: '',
    poster_media: [],
  } as unknown as EventDetail;
}

describe('extractEmbedUrls', () => {
  it('returns headliner event embed when available', () => {
    const detail = stubDetail({
      embed_urls: [
        { url: 'https://open.spotify.com/artist/support1', platform: 'spotify', context: 'support' },
        { url: 'https://open.spotify.com/artist/headliner1', platform: 'spotify', context: 'headliner' },
        { url: 'https://soundcloud.com/support2', platform: 'soundcloud', context: 'support' },
      ],
    });
    expect(extractEmbedUrls(detail)).toEqual([
      'https://open.spotify.com/artist/headliner1',
    ]);
  });

  it('returns first event embed when no headliner context', () => {
    const detail = stubDetail({
      embed_urls: [
        { url: 'https://open.spotify.com/artist/abc', platform: 'spotify' },
        { url: 'https://soundcloud.com/xyz', platform: 'soundcloud' },
      ],
    });
    expect(extractEmbedUrls(detail)).toEqual([
      'https://open.spotify.com/artist/abc',
    ]);
  });

  it('returns YouTube event embed', () => {
    const detail = stubDetail({
      embed_urls: [
        { url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ', platform: 'youtube' },
      ],
    });
    expect(extractEmbedUrls(detail)).toEqual([
      'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
    ]);
  });

  it('returns Bandcamp EmbeddedPlayer URL', () => {
    const detail = stubDetail({
      embed_urls: [
        {
          url: 'https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/',
          platform: 'bandcamp',
        },
      ],
    });
    expect(extractEmbedUrls(detail)).toEqual([
      'https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/',
    ]);
  });

  it('skips Bandcamp share URLs (not embeddable as iframe)', () => {
    const detail = stubDetail({
      embed_urls: [
        { url: 'https://alkerdeel.bandcamp.com/album/xyz', platform: 'bandcamp' },
        { url: 'https://open.spotify.com/artist/abc', platform: 'spotify' },
      ],
    });
    // The share URL fails `isEmbeddable`; the next embeddable entry wins.
    expect(extractEmbedUrls(detail)).toEqual([
      'https://open.spotify.com/artist/abc',
    ]);
  });

  it('returns empty array when no embeds exist', () => {
    expect(extractEmbedUrls(stubDetail())).toEqual([]);
  });

  it('returns empty array when embed_urls is explicitly empty (no performer fallback)', () => {
    expect(extractEmbedUrls(stubDetail({ embed_urls: [] }))).toEqual([]);
  });
});

describe('mergeEmbedsForSave', () => {
  const headliner = { url: 'https://open.spotify.com/artist/headliner1', platform: 'spotify', context: 'headliner' };
  const support = { url: 'https://open.spotify.com/artist/support1', platform: 'spotify', context: 'support' };
  const performer = { url: 'https://soundcloud.com/performer2', platform: 'soundcloud', context: 'performer_2' };

  it('returns empty when user deleted all visible embeds (no hidden re-addition)', () => {
    const result = mergeEmbedsForSave(
      [],
      [headliner, support, performer],
      [headliner.url],
    );
    expect(result).toEqual([]);
  });

  it('preserves hidden embeds when visible list is non-empty', () => {
    const result = mergeEmbedsForSave(
      [headliner],
      [headliner, support, performer],
      [headliner.url],
    );
    expect(result).toEqual([headliner, support, performer]);
  });

  it('returns visible as-is when no event embeds exist', () => {
    const newEmbed = { url: 'https://open.spotify.com/artist/new', platform: 'spotify' };
    expect(mergeEmbedsForSave([newEmbed], [], [])).toEqual([newEmbed]);
  });

  it('returns empty when both visible and event embeds are empty', () => {
    expect(mergeEmbedsForSave([], [], [])).toEqual([]);
  });
});
