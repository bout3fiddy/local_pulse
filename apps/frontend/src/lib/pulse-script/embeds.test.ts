import { describe, it, expect } from 'vitest';
import {
  buildSpotifyEmbedUrl,
  buildSoundCloudEmbedUrl,
  detectEmbed,
  EMBED_PATTERNS,
  normalizeSoundCloudUrl,
  normalizeSpotifyUrl,
  renderSoundCloudEmbed,
  renderSpotifyEmbed,
  renderYouTubeEmbed,
  SOUNDCLOUD_EMBED_PLACEHOLDER_LABEL,
  SOUNDCLOUD_PLAYLIST_HEIGHT,
  SOUNDCLOUD_TRACK_HEIGHT,
  SPOTIFY_COMPACT_HEIGHT,
  SPOTIFY_EMBED_PLACEHOLDER_LABEL,
  SPOTIFY_ENTITY_HEIGHT,
  SPOTIFY_FULL_HEIGHT,
} from './embeds';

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

  it('detects SoundCloud embed URL', () => {
    const result = detectEmbed('https://w.soundcloud.com/player/?url=https%3A%2F%2Fsoundcloud.com%2Fartist%2Ftrack');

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

describe('buildSoundCloudEmbedUrl', () => {
  it('returns embed URL for track permalink', () => {
    const url = 'https://soundcloud.com/artist-name/track-name';
    const result = buildSoundCloudEmbedUrl(url);

    expect(result).toBe('https://w.soundcloud.com/player/?url=https%3A%2F%2Fsoundcloud.com%2Fartist-name%2Ftrack-name');
  });

  it('returns null for invalid SoundCloud URL', () => {
    const result = buildSoundCloudEmbedUrl('https://example.com/not-soundcloud');
    expect(result).toBeNull();
  });
});

describe('normalizeSoundCloudUrl', () => {
  it('normalizes SoundCloud embed URL to permalink', () => {
    const url = 'https://w.soundcloud.com/player/?url=https%3A%2F%2Fsoundcloud.com%2Fartist%2Ftrack';
    expect(normalizeSoundCloudUrl(url)).toBe('https://soundcloud.com/artist/track');
  });

  it('returns null for non-soundcloud URLs', () => {
    expect(normalizeSoundCloudUrl('https://example.com')).toBeNull();
  });
});

describe('renderSoundCloudEmbed', () => {
  const testUrl = 'https://soundcloud.com/artist-name/track-name';

  it('renders a SoundCloud embed placeholder', () => {
    const result = renderSoundCloudEmbed(testUrl);
    expect(result).toContain('expanded-soundcloud-embed');
    expect(result).toContain('expanded-soundcloud-embed--deferred');
    expect(result).toContain(SOUNDCLOUD_EMBED_PLACEHOLDER_LABEL);
  });

  it('renders playlist height for sets', () => {
    const playlistUrl = 'https://soundcloud.com/artist-name/sets/live-set';
    const result = renderSoundCloudEmbed(playlistUrl);
    expect(result).toContain(`data-embed-height=\"${SOUNDCLOUD_PLAYLIST_HEIGHT}\"`);
  });

  it('uses track height for tracks', () => {
    const result = renderSoundCloudEmbed(testUrl);
    expect(result).toContain(`data-embed-height=\"${SOUNDCLOUD_TRACK_HEIGHT}\"`);
  });
});

describe('EMBED_PATTERNS', () => {
  it('spotify pattern matches valid URLs', () => {
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/artist/abc123')).toBe(true);
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/track/abc123')).toBe(true);
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/album/abc123')).toBe(true);
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/playlist/abc123')).toBe(true);
    expect(EMBED_PATTERNS.spotify.test('https://open.spotify.com/embed/artist/abc123')).toBe(true);
  });

  it('youtube pattern matches valid URLs', () => {
    expect(EMBED_PATTERNS.youtube.test('https://www.youtube.com/watch?v=abc123')).toBe(true);
    expect(EMBED_PATTERNS.youtube.test('https://youtu.be/abc123')).toBe(true);
  });
});

describe('normalizeSpotifyUrl', () => {
  it('normalizes embed URLs to canonical artist URLs', () => {
    const url = 'https://open.spotify.com/embed/artist/abc123?utm_source=generator';
    expect(normalizeSpotifyUrl(url)).toBe('https://open.spotify.com/artist/abc123');
  });

  it('returns null for non-spotify URLs', () => {
    expect(normalizeSpotifyUrl('https://example.com')).toBeNull();
  });
});

describe('renderSpotifyEmbed', () => {
  const testUrl = 'https://open.spotify.com/artist/0k17h0D3J5VfsdmQ1iZtE9';

  it('renders a deferred embed placeholder by default', () => {
    const result = renderSpotifyEmbed(testUrl);

    expect(result).toContain('expanded-spotify-embed');
    expect(result).toContain('expanded-spotify-embed--deferred');
    expect(result).toContain('data-embed-url=');
    expect(result).toContain(SPOTIFY_EMBED_PLACEHOLDER_LABEL);
  });

  it('renders deferred embed when compact is false', () => {
    const result = renderSpotifyEmbed(testUrl, { compact: false });

    expect(result).not.toContain('expanded-spotify-embed--compact');
  });

  it('renders compact deferred embed when compact is true', () => {
    const result = renderSpotifyEmbed(testUrl, { compact: true });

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

  it('entity embed has correct height of 152px', () => {
    expect(SPOTIFY_ENTITY_HEIGHT).toBe(152);
  });
});

describe('renderYouTubeEmbed', () => {
  it('renders embeds without allowfullscreen attribute', () => {
    const result = renderYouTubeEmbed('https://www.youtube.com/watch?v=abc123');

    expect(result).toContain('youtube.com/embed/abc123');
    expect(result).toContain('allow=');
    expect(result).toContain('fullscreen');
    expect(result).not.toContain('allowfullscreen');
  });
});
