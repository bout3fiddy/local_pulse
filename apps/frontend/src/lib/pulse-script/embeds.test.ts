import { describe, it, expect } from 'vitest';
import { buildSpotifyEmbedUrl, detectEmbed, EMBED_PATTERNS, renderSpotifyEmbed, SPOTIFY_COMPACT_HEIGHT, SPOTIFY_FULL_HEIGHT, extractSpotifyId } from './embeds';

describe('buildSpotifyEmbedUrl', () => {
  it('returns embed URL for artist link', () => {
    const url = 'https://open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9';
    const result = buildSpotifyEmbedUrl(url);

    expect(result).toBe('https://open.spotify.com/embed/artist/0k17h0D3J5VfsdmQ1iZtE9?utm_source=generator&theme=0');
  });

  it('returns embed URL for track link', () => {
    const url = 'https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT';
    const result = buildSpotifyEmbedUrl(url);

    expect(result).toBe('https://open.spotify.com/embed/track/4cOdK2wGLETKBW3PvgPWqT?utm_source=generator&theme=0');
  });

  it('returns embed URL for album link', () => {
    const url = 'https://open.spotify.com/album/5Z9iiGl2FcIfa3BMiv6OIw';
    const result = buildSpotifyEmbedUrl(url);

    expect(result).toBe('https://open.spotify.com/embed/album/5Z9iiGl2FcIfa3BMiv6OIw?utm_source=generator&theme=0');
  });

  it('returns embed URL for playlist link', () => {
    const url = 'https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M';
    const result = buildSpotifyEmbedUrl(url);

    expect(result).toBe('https://open.spotify.com/embed/playlist/37i9dQZF1DXcBWIGoYBM5M?utm_source=generator&theme=0');
  });

  it('handles URLs without https://', () => {
    const url = 'open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9';
    const result = buildSpotifyEmbedUrl(url);

    expect(result).toBe('https://open.spotify.com/embed/artist/0k17h0D3J5VfsdmQ1iZtE9?utm_source=generator&theme=0');
  });

  it('supports dark theme parameter', () => {
    const url = 'https://open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9';
    const result = buildSpotifyEmbedUrl(url, '1');

    expect(result).toBe('https://open.spotify.com/embed/artist/0k17h0D3J5VfsdmQ1iZtE9?utm_source=generator&theme=1');
  });

  it('returns null for invalid Spotify URL', () => {
    const url = 'https://youtube.com/watch?v=abc123';
    const result = buildSpotifyEmbedUrl(url);

    expect(result).toBeNull();
  });

  it('returns null for malformed Spotify URL', () => {
    const url = 'https://open.spotify.com/invalid/123';
    const result = buildSpotifyEmbedUrl(url);

    expect(result).toBeNull();
  });

  it('returns null for empty string', () => {
    const result = buildSpotifyEmbedUrl('');

    expect(result).toBeNull();
  });
});

describe('detectEmbed', () => {
  it('detects Spotify artist URL', () => {
    const result = detectEmbed('https://open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9');

    expect(result).not.toBeNull();
    expect(result?.type).toBe('spotify');
  });

  it('detects YouTube URL', () => {
    const result = detectEmbed('https://www.youtube.com/watch?v=dQw4w9WgXcQ');

    expect(result).not.toBeNull();
    expect(result?.type).toBe('youtube');
  });

  it('detects YouTube short URL', () => {
    const result = detectEmbed('https://youtu.be/dQw4w9WgXcQ');

    expect(result).not.toBeNull();
    expect(result?.type).toBe('youtube');
  });

  it('detects SoundCloud URL', () => {
    const result = detectEmbed('https://soundcloud.com/artist-name/track-name');

    expect(result).not.toBeNull();
    expect(result?.type).toBe('soundcloud');
  });

  it('detects Bandcamp URL', () => {
    const result = detectEmbed('https://artist.bandcamp.com');

    expect(result).not.toBeNull();
    expect(result?.type).toBe('bandcamp');
  });

  it('returns null for non-embed URL', () => {
    const result = detectEmbed('https://example.com/page');

    expect(result).toBeNull();
  });
});

describe('EMBED_PATTERNS', () => {
  it('spotify pattern matches valid URLs', () => {
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/artist/abc123')).toBe(true);
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/track/abc123')).toBe(true);
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/album/abc123')).toBe(true);
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/playlist/abc123')).toBe(true);
  });

  it('youtube pattern matches valid URLs', () => {
    expect(EMBED_PATTERNS.youtube.test('https://www.youtube.com/watch?v=abc123')).toBe(true);
    expect(EMBED_PATTERNS.youtube.test('https://youtu.be/abc123')).toBe(true);
  });
});

describe('renderSpotifyEmbed', () => {
  const testUrl = 'https://open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9';

  it('renders full-height embed by default', () => {
    const result = renderSpotifyEmbed(testUrl);

    expect(result).toContain(`height="${SPOTIFY_FULL_HEIGHT}"`);
    expect(result).toContain('expanded-spotify-embed');
    expect(result).not.toContain('expanded-spotify-embed--compact');
  });

  it('renders full-height embed when compact is false', () => {
    const result = renderSpotifyEmbed(testUrl, { compact: false });

    expect(result).toContain(`height="${SPOTIFY_FULL_HEIGHT}"`);
    expect(result).not.toContain('expanded-spotify-embed--compact');
  });

  it('renders compact embed when compact is true', () => {
    const result = renderSpotifyEmbed(testUrl, { compact: true });

    expect(result).toContain(`height="${SPOTIFY_COMPACT_HEIGHT}"`);
    expect(result).toContain('expanded-spotify-embed--compact');
  });

  it('returns empty string for invalid URL', () => {
    const result = renderSpotifyEmbed('https://invalid.com/not-spotify');

    expect(result).toBe('');
  });

  it('compact embed has correct height of 80px', () => {
    expect(SPOTIFY_COMPACT_HEIGHT).toBe(80);
  });

  it('full embed has correct height of 352px', () => {
    expect(SPOTIFY_FULL_HEIGHT).toBe(352);
  });
});

describe('extractSpotifyId', () => {
  it('extracts type:id from artist URL', () => {
    const result = extractSpotifyId('https://open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9');

    expect(result).toBe('artist:0k17h0D3J5VfsdmQ1iZtE9');
  });

  it('extracts type:id from track URL', () => {
    const result = extractSpotifyId('https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT');

    expect(result).toBe('track:4cOdK2wGLETKBW3PvgPWqT');
  });

  it('extracts type:id from album URL', () => {
    const result = extractSpotifyId('https://open.spotify.com/album/5Z9iiGl2FcIfa3BMiv6OIw');

    expect(result).toBe('album:5Z9iiGl2FcIfa3BMiv6OIw');
  });

  it('extracts type:id from playlist URL', () => {
    const result = extractSpotifyId('https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M');

    expect(result).toBe('playlist:37i9dQZF1DXcBWIGoYBM5M');
  });

  it('handles URLs without https://', () => {
    const result = extractSpotifyId('open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9');

    expect(result).toBe('artist:0k17h0D3J5VfsdmQ1iZtE9');
  });

  it('returns null for non-Spotify URL', () => {
    const result = extractSpotifyId('https://youtube.com/watch?v=abc123');

    expect(result).toBeNull();
  });

  it('returns null for invalid Spotify URL', () => {
    const result = extractSpotifyId('https://open.spotify.com/invalid/123');

    expect(result).toBeNull();
  });

  it('returns null for empty string', () => {
    const result = extractSpotifyId('');

    expect(result).toBeNull();
  });

  it('same URL produces same ID (idempotent)', () => {
    const url = 'https://open.spotify.com/artist/0ikiOZC4SDG6OrgHLESydg';
    const result1 = extractSpotifyId(url);
    const result2 = extractSpotifyId(url);

    expect(result1).toBe(result2);
    expect(result1).toBe('artist:0ikiOZC4SDG6OrgHLESydg');
  });

  it('different types with same ID produce different results', () => {
    const artistUrl = 'https://open.spotify.com/artist/abc123';
    const trackUrl = 'https://open.spotify.com/track/abc123';

    const artistId = extractSpotifyId(artistUrl);
    const trackId = extractSpotifyId(trackUrl);

    expect(artistId).toBe('artist:abc123');
    expect(trackId).toBe('track:abc123');
    expect(artistId).not.toBe(trackId);
  });
});
