import type { EmbedMatch } from './types';
import { escapeHtml } from './utils';

export const EMBED_PATTERNS = {
  spotify: /(?:https?:\/\/)?(?:open\.)?spotify\.com\/(artist|track|album|playlist)\/([a-zA-Z0-9]+)/,
  youtube: /(?:https?:\/\/)?(?:www\.)?(?:youtube\.com\/watch\?v=|youtu\.be\/)([a-zA-Z0-9_-]+)/,
  soundcloud: /(?:https?:\/\/)?soundcloud\.com\/([a-zA-Z0-9_-]+\/[a-zA-Z0-9_-]+)/,
  bandcamp: /(?:https?:\/\/)?([a-zA-Z0-9_-]+)\.bandcamp\.com/,
};

export function detectEmbed(url: string): EmbedMatch | null {
  for (const [type, pattern] of Object.entries(EMBED_PATTERNS)) {
    const match = url.match(pattern);
    if (match) {
      return { type: type as EmbedMatch['type'], match };
    }
  }
  return null;
}

export function buildSpotifyEmbedUrl(url: string, theme: '0' | '1' = '0'): string | null {
  const match = url.match(EMBED_PATTERNS.spotify);
  if (!match) return null;

  const [, type, id] = match;
  return `https://open.spotify.com/embed/${type}/${id}?utm_source=generator&theme=${theme}`;
}

export interface SpotifyEmbedOptions {
  /** Compact mode: native compact player (152px) with prev/next controls vs full tracklist (352px) */
  compact?: boolean;
}

/** Height for compact Spotify embed (single-track player with prev/next controls) */
export const SPOTIFY_COMPACT_HEIGHT = 152;
/** Height for full Spotify embed (track list view) */
export const SPOTIFY_FULL_HEIGHT = 352;

export function renderSpotifyEmbed(url: string, options: SpotifyEmbedOptions = {}): string {
  const embedUrl = buildSpotifyEmbedUrl(url);
  if (!embedUrl) return '';

  const { compact = false } = options;
  const height = compact ? SPOTIFY_COMPACT_HEIGHT : SPOTIFY_FULL_HEIGHT;
  const compactClass = compact ? ' expanded-spotify-embed--compact' : '';

  return `
    <div class="expanded-spotify-embed${compactClass}">
      <iframe
        src="${escapeHtml(embedUrl)}"
        width="100%"
        height="${height}"
        frameborder="0"
        allowfullscreen=""
        allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
        loading="lazy"
      ></iframe>
    </div>
  `.trim();
}

export function renderYouTubeEmbed(url: string): string {
  const match = url.match(EMBED_PATTERNS.youtube);
  if (!match) return '';

  const videoId = match[1];
  return `
    <div class="expanded-media-embed">
      <iframe
        src="https://www.youtube.com/embed/${escapeHtml(videoId)}"
        frameborder="0"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        allowfullscreen
        loading="lazy"
      ></iframe>
    </div>
  `.trim();
}

export const SOCIAL_PATTERNS: Record<string, RegExp> = {
  instagram: /instagram\.com/,
  facebook: /facebook\.com/,
  twitter: /twitter\.com|x\.com/,
  spotify: /spotify\.com/,
  youtube: /youtube\.com|youtu\.be/,
  soundcloud: /soundcloud\.com/,
  bandcamp: /bandcamp\.com/,
};

/** Icon paths for social platforms - use these with <img> tags */
export const SOCIAL_ICONS: Record<string, string> = {
  instagram: '/icons/social/instagram.svg',
  facebook: '/icons/social/facebook.svg',
  twitter: '/icons/social/x-twitter.svg',
  spotify: '/icons/social/spotify.svg',
  youtube: '/icons/social/youtube.svg',
  soundcloud: '/icons/social/soundcloud.svg',
  bandcamp: '/icons/social/bandcamp.svg',
  website: '/icons/social/website.svg',
};

/** @deprecated Use SOCIAL_ICONS instead */
export const SOCIAL_EMOJIS: Record<string, string> = {
  instagram: '📷',
  facebook: '📘',
  twitter: '🐦',
  spotify: '🎵',
  youtube: '📺',
  soundcloud: '☁️',
  bandcamp: '🎶',
};

/** @deprecated Use SOCIAL_ICONS instead */
export const PLATFORM_EMOJIS: Record<string, string> = {
  youtube: '📺',
  soundcloud: '☁️',
  bandcamp: '🎶',
};
