import { describe, expect, it } from 'vitest';
import {
  SPOTIFY_URL_RE,
  SOUNDCLOUD_URL_RE,
  YOUTUBE_URL_RE,
  buildSpotifyEmbedUrl,
  buildSoundCloudEmbedUrl,
  buildYouTubeEmbedUrl,
} from './eventPageEmbeds';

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
