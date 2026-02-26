export const PULSE_SCRIPT_DOMPURIFY_CONFIG = {
  ALLOWED_TAGS: [
    'h1',
    'h2',
    'h3',
    'h4',
    'h5',
    'h6',
    'p',
    'br',
    'hr',
    'div',
    'span',
    'ul',
    'ol',
    'li',
    'strong',
    'b',
    'em',
    'i',
    'u',
    's',
    'strike',
    'code',
    'pre',
    'blockquote',
    'a',
    'img',
    'table',
    'thead',
    'tbody',
    'tr',
    'th',
    'td',
    'iframe',
  ],
  ALLOWED_ATTR: [
    'class',
    'id',
    'title',
    'href',
    'target',
    'rel',
    'data-entity-type',
    'data-entity-name',
    'data-event-type',
    'src',
    'alt',
    'width',
    'height',
    'loading',
    'data-origin',
    'data-field',
    'data-embed-provider',
    'data-embed-url',
    'data-embed-height',
    'colspan',
    'rowspan',
    'allow',
    'frameborder',
  ],
  ADD_TAGS: ['iframe'],
  ADD_ATTR: ['target', 'allow', 'frameborder'],
};

export const PULSE_SCRIPT_ALLOWED_IFRAME_SOURCES = [
  /^https?:\/\/open\.spotify\.com\/embed\//i,
  /^https?:\/\/(www\.)?youtube\.com\/embed\//i,
  /^https?:\/\/youtu\.be\//i,
  /^https?:\/\/w\.soundcloud\.com\/player\//i,
] as const;

export const SPOTIFY_EMBED_SELECTOR = '.expanded-spotify-embed--deferred';
export const SPOTIFY_ACTIVE_SELECTOR = '.expanded-spotify-embed--active';
export const SPOTIFY_INTERSECTION_ROOT_MARGIN = '200px 0px';
export const SPOTIFY_INTERSECTION_THRESHOLD = 0.15;
export const SPOTIFY_IFRAME_ALLOW =
  'autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture';
export const SPOTIFY_IFRAME_TITLE = 'Spotify player';
export const SPOTIFY_INTERSECTION_OPTIONS: IntersectionObserverInit = {
  root: null,
  rootMargin: SPOTIFY_INTERSECTION_ROOT_MARGIN,
  threshold: SPOTIFY_INTERSECTION_THRESHOLD,
};

export const SOUNDCLOUD_EMBED_SELECTOR = '.expanded-soundcloud-embed--deferred';
export const SOUNDCLOUD_ACTIVE_SELECTOR = '.expanded-soundcloud-embed--active';
export const SOUNDCLOUD_INTERSECTION_ROOT_MARGIN = '200px 0px';
export const SOUNDCLOUD_INTERSECTION_THRESHOLD = 0.15;
export const SOUNDCLOUD_IFRAME_ALLOW =
  'autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture';
export const SOUNDCLOUD_IFRAME_TITLE = 'SoundCloud player';
export const SOUNDCLOUD_INTERSECTION_OPTIONS: IntersectionObserverInit = {
  root: null,
  rootMargin: SOUNDCLOUD_INTERSECTION_ROOT_MARGIN,
  threshold: SOUNDCLOUD_INTERSECTION_THRESHOLD,
};

export const ENTITY_HIGHLIGHT_CLASSES = ['ring-2', 'ring-accent-blue'] as const;
export const ENTITY_HIGHLIGHT_TIMEOUT_MS = 2000;
export const COMPACT_MOBILE_MEDIA_QUERY = '(max-width: 640px)';
