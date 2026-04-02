import { describe, expect, it } from 'vitest';
import type { EventDetail } from '@/types/event';
import {
  SPOTIFY_URL_RE,
  SOUNDCLOUD_URL_RE,
  YOUTUBE_URL_RE,
  buildSpotifyEmbedUrl,
  buildSoundCloudEmbedUrl,
  buildYouTubeEmbedUrl,
  extractEmbedUrls,
  mergeEmbedsForSave,
} from './eventPageEmbeds';

/** Minimal EventDetail stub for testing extractEmbedUrls. */
function stubDetail(
  overrides: {
    embed_urls?: EventDetail['event']['embed_urls'];
    performers?: Partial<EventDetail['performers'][number]>[];
  } = {},
): EventDetail {
  return {
    event: { embed_urls: overrides.embed_urls ?? null },
    performers: (overrides.performers ?? []) as EventDetail['performers'],
    venue: null,
    poster: {} as EventDetail['poster'],
    poster_url: '',
    poster_media: [],
  } as unknown as EventDetail;
}

describe('YOUTUBE_URL_RE', () => {
  it('matches youtube.com/watch URLs', () => {
    expect(YOUTUBE_URL_RE.test('https://www.youtube.com/watch?v=dQw4w9WgXcQ')).toBe(true);
  });

  it('matches youtu.be short URLs', () => {
    expect(YOUTUBE_URL_RE.test('https://youtu.be/dQw4w9WgXcQ')).toBe(true);
  });

  it('matches youtube.com/embed URLs', () => {
    expect(YOUTUBE_URL_RE.test('https://www.youtube.com/embed/dQw4w9WgXcQ')).toBe(true);
  });

  it('matches without www', () => {
    expect(YOUTUBE_URL_RE.test('https://youtube.com/watch?v=dQw4w9WgXcQ')).toBe(true);
  });

  it('does not match unrelated URLs', () => {
    expect(YOUTUBE_URL_RE.test('https://vimeo.com/123456')).toBe(false);
    expect(YOUTUBE_URL_RE.test('https://example.com')).toBe(false);
  });
});

describe('buildYouTubeEmbedUrl', () => {
  it('converts youtube.com/watch?v= to embed URL', () => {
    expect(buildYouTubeEmbedUrl('https://www.youtube.com/watch?v=dQw4w9WgXcQ'))
      .toBe('https://www.youtube.com/embed/dQw4w9WgXcQ');
  });

  it('converts youtu.be/ short URL to embed URL', () => {
    expect(buildYouTubeEmbedUrl('https://youtu.be/dQw4w9WgXcQ'))
      .toBe('https://www.youtube.com/embed/dQw4w9WgXcQ');
  });

  it('normalizes youtube.com/embed/ URL', () => {
    expect(buildYouTubeEmbedUrl('https://www.youtube.com/embed/dQw4w9WgXcQ'))
      .toBe('https://www.youtube.com/embed/dQw4w9WgXcQ');
  });

  it('handles watch URL with extra query params', () => {
    expect(buildYouTubeEmbedUrl('https://www.youtube.com/watch?feature=share&v=dQw4w9WgXcQ'))
      .toBe('https://www.youtube.com/embed/dQw4w9WgXcQ');
  });

  it('returns null for non-YouTube URLs', () => {
    expect(buildYouTubeEmbedUrl('https://vimeo.com/123456')).toBeNull();
  });

  it('returns null for YouTube URLs without a valid video ID', () => {
    expect(buildYouTubeEmbedUrl('https://www.youtube.com/watch?v=short')).toBeNull();
  });
});

describe('existing embed builders', () => {
  it('SPOTIFY_URL_RE matches Spotify URLs', () => {
    expect(SPOTIFY_URL_RE.test('https://open.spotify.com/artist/abc123')).toBe(true);
  });

  it('buildSpotifyEmbedUrl converts artist URL', () => {
    expect(buildSpotifyEmbedUrl('https://open.spotify.com/artist/abc123'))
      .toBe('https://open.spotify.com/embed/artist/abc123?utm_source=generator&theme=0');
  });

  it('SOUNDCLOUD_URL_RE matches SoundCloud URLs', () => {
    expect(SOUNDCLOUD_URL_RE.test('https://soundcloud.com/artist-name')).toBe(true);
  });

  it('buildSoundCloudEmbedUrl converts regular URL', () => {
    const result = buildSoundCloudEmbedUrl('https://soundcloud.com/artist-name');
    expect(result).toContain('w.soundcloud.com/player');
    expect(result).toContain('artist-name');
  });
});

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

  it('falls back to performer Spotify when no event embeds', () => {
    const detail = stubDetail({
      performers: [
        { spotify: { spotify_id: 'abc123' } },
      ],
    });
    expect(extractEmbedUrls(detail)).toEqual([
      'https://open.spotify.com/artist/abc123',
    ]);
  });

  it('falls back to performer SoundCloud when no Spotify', () => {
    const detail = stubDetail({
      performers: [
        { soundcloud: { url: 'https://soundcloud.com/artist-name' } },
      ],
    });
    expect(extractEmbedUrls(detail)).toEqual([
      'https://soundcloud.com/artist-name',
    ]);
  });

  it('returns empty array when no embeds exist', () => {
    const detail = stubDetail();
    expect(extractEmbedUrls(detail)).toEqual([]);
  });

  it('skips unenriched performers and uses first enriched one', () => {
    const detail = stubDetail({
      performers: [
        { spotify: null, soundcloud: null },
        { spotify: { spotify_id: 'second' } },
      ],
    });
    expect(extractEmbedUrls(detail)).toEqual([
      'https://open.spotify.com/artist/second',
    ]);
  });

  it('prefers spotify.url over constructed spotify_id URL', () => {
    const detail = stubDetail({
      performers: [
        {
          spotify: {
            url: 'https://open.spotify.com/artist/fromUrl',
            spotify_id: 'fromId',
          },
        },
      ],
    });
    expect(extractEmbedUrls(detail)).toEqual([
      'https://open.spotify.com/artist/fromUrl',
    ]);
  });
});

describe('mergeEmbedsForSave', () => {
  const headliner = { url: 'https://open.spotify.com/artist/headliner1', platform: 'spotify', context: 'headliner' };
  const support = { url: 'https://open.spotify.com/artist/support1', platform: 'spotify', context: 'support' };
  const performer = { url: 'https://soundcloud.com/performer2', platform: 'soundcloud', context: 'performer_2' };

  it('returns empty when user deleted all visible embeds (no hidden re-addition)', () => {
    // Regression: deleting the one displayed embed should not silently re-add
    // hidden per-performer entries that surface on the next page load.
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
