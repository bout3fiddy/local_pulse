import { createEffect, createMemo, createSignal, onCleanup } from 'solid-js';
import DOMPurify from 'dompurify';
import { renderDocument, type RenderOptions } from '@/lib/pulse-script/interpreter';
import {
  SPOTIFY_COMPACT_HEIGHT,
  SPOTIFY_ENTITY_HEIGHT,
  SPOTIFY_FULL_HEIGHT,
  SOUNDCLOUD_TRACK_HEIGHT,
} from '@/lib/pulse-script/embeds';
import { sanitizeUrl } from '@/lib/pulse-script/utils';
import {
  acquirePrewarmedSpotifyEmbedIframe,
  releasePrewarmedSpotifyEmbedIframe,
} from '@/lib/spotify/embedPrewarm';

interface PulseScriptRendererProps {
  markdown: string;
  class?: string;
  venueMapsUrl?: string;
  venueOverride?: RenderOptions['venueOverride'];
  /**
   * Compact mode for featured cards:
   * - Only renders the first Spotify embed
   * - Uses smaller player height (80px)
   * - Skips entity cards
   */
  compact?: boolean;
}

const DOMPURIFY_CONFIG = {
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

const ALLOWED_IFRAME_SOURCES = [
  /^https?:\/\/open\.spotify\.com\/embed\//i,
  /^https?:\/\/(www\.)?youtube\.com\/embed\//i,
  /^https?:\/\/youtu\.be\//i,
  /^https?:\/\/w\.soundcloud\.com\/player\//i,
];

const SPOTIFY_EMBED_SELECTOR = '.expanded-spotify-embed--deferred';
const SPOTIFY_ACTIVE_SELECTOR = '.expanded-spotify-embed--active';
const SPOTIFY_INTERSECTION_ROOT_MARGIN = '200px 0px';
const SPOTIFY_INTERSECTION_THRESHOLD = 0.15;
const SPOTIFY_IFRAME_ALLOW =
  'autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture';
const SPOTIFY_IFRAME_TITLE = 'Spotify player';
const SPOTIFY_INTERSECTION_OPTIONS: IntersectionObserverInit = {
  root: null,
  rootMargin: SPOTIFY_INTERSECTION_ROOT_MARGIN,
  threshold: SPOTIFY_INTERSECTION_THRESHOLD,
};
const SOUNDCLOUD_EMBED_SELECTOR = '.expanded-soundcloud-embed--deferred';
const SOUNDCLOUD_ACTIVE_SELECTOR = '.expanded-soundcloud-embed--active';
const SOUNDCLOUD_INTERSECTION_ROOT_MARGIN = '200px 0px';
const SOUNDCLOUD_INTERSECTION_THRESHOLD = 0.15;
const SOUNDCLOUD_IFRAME_ALLOW =
  'autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture';
const SOUNDCLOUD_IFRAME_TITLE = 'SoundCloud player';
const SOUNDCLOUD_INTERSECTION_OPTIONS: IntersectionObserverInit = {
  root: null,
  rootMargin: SOUNDCLOUD_INTERSECTION_ROOT_MARGIN,
  threshold: SOUNDCLOUD_INTERSECTION_THRESHOLD,
};
const ENTITY_HIGHLIGHT_CLASSES = ['ring-2', 'ring-accent-blue'] as const;
const ENTITY_HIGHLIGHT_TIMEOUT_MS = 2000;
const COMPACT_MOBILE_MEDIA_QUERY = '(max-width: 640px)';

function isAllowedIframeSource(src: string): boolean {
  return ALLOWED_IFRAME_SOURCES.some((pattern) => pattern.test(src));
}

function stripUnapprovedIframes(html: string): string {
  if (typeof DOMParser === 'undefined') {
    return html;
  }

  const document = new DOMParser().parseFromString(html, 'text/html');
  const iframes = document.querySelectorAll('iframe');
  iframes.forEach((iframe) => {
    const src = iframe.getAttribute('src') ?? '';
    if (!isAllowedIframeSource(src)) {
      iframe.remove();
    }
  });

  return document.body.innerHTML;
}

function sanitizePulseScriptHtml(rawHtml: string): string {
  const sanitized = DOMPurify.sanitize(rawHtml, DOMPURIFY_CONFIG);
  return stripUnapprovedIframes(sanitized);
}

function getSpotifyEmbedHeight(wrapper: HTMLElement): number {
  if (wrapper.classList.contains('expanded-spotify-embed--compact')) {
    return SPOTIFY_COMPACT_HEIGHT;
  }
  if (wrapper.classList.contains('expanded-spotify-embed--entity')) {
    return SPOTIFY_ENTITY_HEIGHT;
  }
  return SPOTIFY_FULL_HEIGHT;
}

function deactivateSpotifyEmbed(wrapper: HTMLElement): void {
  const iframe = wrapper.querySelector('iframe');
  if (iframe) {
    const embedUrl = wrapper.getAttribute('data-embed-url') ?? iframe.getAttribute('src') ?? '';
    if (embedUrl && isAllowedIframeSource(embedUrl)) {
      releasePrewarmedSpotifyEmbedIframe(embedUrl, iframe as HTMLIFrameElement, {
        allow: SPOTIFY_IFRAME_ALLOW,
        title: SPOTIFY_IFRAME_TITLE,
      });
    } else {
      iframe.remove();
    }
  }
  wrapper.classList.remove('expanded-spotify-embed--active');
}

function activateSpotifyEmbed(wrapper: HTMLElement): void {
  if (wrapper.querySelector('iframe')) {
    wrapper.classList.add('expanded-spotify-embed--active');
    return;
  }

  const embedUrl = wrapper.getAttribute('data-embed-url');
  if (!embedUrl || !isAllowedIframeSource(embedUrl)) return;

  const iframe =
    acquirePrewarmedSpotifyEmbedIframe(embedUrl) ?? document.createElement('iframe');
  // If we acquired a prewarmed iframe, it already has `src` set and may have
  // started loading; re-setting `src` can trigger an unnecessary reload.
  if (iframe.getAttribute('src') !== embedUrl) {
    iframe.setAttribute('src', embedUrl);
  }
  iframe.setAttribute('width', '100%');
  iframe.setAttribute('height', getSpotifyEmbedHeight(wrapper).toString());
  iframe.setAttribute('frameborder', '0');
  iframe.setAttribute('allow', SPOTIFY_IFRAME_ALLOW);
  iframe.setAttribute('loading', 'lazy');
  iframe.setAttribute('title', SPOTIFY_IFRAME_TITLE);

  wrapper.classList.add('expanded-spotify-embed--active');
  wrapper.appendChild(iframe);
}

function getDeferredSpotifyEmbeds(container: HTMLElement): NodeListOf<HTMLElement> {
  return container.querySelectorAll<HTMLElement>(SPOTIFY_EMBED_SELECTOR);
}

function observeDeferredSpotifyEmbeds(
  container: HTMLElement,
  observer: IntersectionObserver,
  observedEmbeds: Set<HTMLElement>
): void {
  const deferredEmbeds = getDeferredSpotifyEmbeds(container);
  deferredEmbeds.forEach((wrapper) => {
    if (observedEmbeds.has(wrapper)) return;
    observer.observe(wrapper);
    observedEmbeds.add(wrapper);
  });
}

function getSoundCloudEmbedHeight(wrapper: HTMLElement): number {
  const heightAttr = wrapper.getAttribute('data-embed-height');
  if (heightAttr) {
    const parsed = Number(heightAttr);
    if (!Number.isNaN(parsed) && parsed > 0) {
      return parsed;
    }
  }
  return SOUNDCLOUD_TRACK_HEIGHT;
}

function deactivateSoundCloudEmbed(wrapper: HTMLElement): void {
  const iframe = wrapper.querySelector('iframe');
  if (iframe) {
    iframe.remove();
  }
  wrapper.classList.remove('expanded-soundcloud-embed--active');
}

function activateSoundCloudEmbed(wrapper: HTMLElement): void {
  if (wrapper.querySelector('iframe')) {
    wrapper.classList.add('expanded-soundcloud-embed--active');
    return;
  }

  const embedUrl = wrapper.getAttribute('data-embed-url');
  if (!embedUrl || !isAllowedIframeSource(embedUrl)) return;

  const iframe = document.createElement('iframe');
  iframe.setAttribute('src', embedUrl);
  iframe.setAttribute('width', '100%');
  iframe.setAttribute('height', getSoundCloudEmbedHeight(wrapper).toString());
  iframe.setAttribute('frameborder', '0');
  iframe.setAttribute('allow', SOUNDCLOUD_IFRAME_ALLOW);
  iframe.setAttribute('loading', 'lazy');
  iframe.setAttribute('title', SOUNDCLOUD_IFRAME_TITLE);

  wrapper.classList.add('expanded-soundcloud-embed--active');
  wrapper.appendChild(iframe);
}

function getDeferredSoundCloudEmbeds(container: HTMLElement): NodeListOf<HTMLElement> {
  return container.querySelectorAll<HTMLElement>(SOUNDCLOUD_EMBED_SELECTOR);
}

function observeDeferredSoundCloudEmbeds(
  container: HTMLElement,
  observer: IntersectionObserver,
  observedEmbeds: Set<HTMLElement>
): void {
  const deferredEmbeds = getDeferredSoundCloudEmbeds(container);
  deferredEmbeds.forEach((wrapper) => {
    if (observedEmbeds.has(wrapper)) return;
    observer.observe(wrapper);
    observedEmbeds.add(wrapper);
  });
}

function shouldTruncateCompactMobileContent(compact: boolean | undefined): boolean {
  if (!compact) return false;
  if (typeof window === 'undefined') return false;
  if (typeof window.matchMedia !== 'function') return false;
  return window.matchMedia(COMPACT_MOBILE_MEDIA_QUERY).matches;
}

function truncateCompactMobileContent(container: HTMLElement): void {
  const paragraphs = Array.from(
    container.querySelectorAll<HTMLElement>('.expanded-event-description')
  );

  const spotifyEmbeds = Array.from(
    container.querySelectorAll<HTMLElement>('.expanded-spotify-embed')
  );
  const spotifyEmbed = spotifyEmbeds[0] ?? null;

  if (spotifyEmbed) {
    // Prefer keeping the first text paragraph (not an embed-only wrapper).
    const textParagraph =
      paragraphs.find(
        (paragraph) =>
          !paragraph.querySelector('.expanded-spotify-embed') &&
          (paragraph.textContent ?? '').trim() !== ''
      ) ?? paragraphs[0] ?? null;

    if (textParagraph) {
      // Always pull the embed out of any paragraph wrapper so it doesn't get line-clamped.
      textParagraph.insertAdjacentElement('afterend', spotifyEmbed);
    }

    paragraphs.forEach((paragraph) => {
      if (textParagraph && paragraph === textParagraph) return;
      paragraph.remove();
    });

    if (textParagraph && (textParagraph.textContent ?? '').trim() === '') {
      // If the kept paragraph only contained the embed, drop it (embed stays mounted).
      textParagraph.remove();
    }

    spotifyEmbeds.slice(1).forEach((embed) => embed.remove());
    return;
  }

  if (paragraphs.length === 0) return;
  paragraphs.slice(2).forEach((paragraph) => paragraph.remove());
}

function PulseScriptRenderer(props: PulseScriptRendererProps) {
  const [containerRef, setContainerRef] = createSignal<HTMLDivElement | null>(null);

  const renderedHtml = createMemo(() => {
    if (!props.markdown) return '';
    const options: RenderOptions = { compact: props.compact, venueOverride: props.venueOverride };
    const rawHtml = renderDocument(props.markdown, options);
    return sanitizePulseScriptHtml(rawHtml);
  });

  createEffect(() => {
    const container = containerRef();
    if (!container) return;

    const html = renderedHtml();
    container.innerHTML = html;

    if (shouldTruncateCompactMobileContent(props.compact)) {
      truncateCompactMobileContent(container);
    }
  });

  createEffect(() => {
    renderedHtml();
    const mapsUrl = props.venueMapsUrl;
    const container = containerRef();
    if (!container || !mapsUrl) return;
    const safeUrl = sanitizeUrl(mapsUrl);
    if (!safeUrl) return;
    const links = container.querySelectorAll<HTMLAnchorElement>('.expanded-venue-address-link');
    links.forEach((link) => {
      if (link.getAttribute('href') !== safeUrl) {
        link.setAttribute('href', safeUrl);
      }
    });
  });

  createEffect(() => {
    const container = containerRef();
    if (!container) return;

    const cleanupEntity = setupEntityHandlers(container);
    const cleanupEmbeds = setupSpotifyEmbedHandlers(container);
    const cleanupSoundCloud = setupSoundCloudEmbedHandlers(container);
    onCleanup(() => {
      cleanupEntity();
      cleanupEmbeds();
      cleanupSoundCloud();
    });
  });

  return (
    <div
      ref={setContainerRef}
      class={`pulse-script-rendered ${props.class ?? ''}`}
    />
  );
}

function setupEntityHandlers(container: HTMLElement): () => void {
  const handleClick = (event: MouseEvent) => {
    const target = event.target as HTMLElement | null;
    const chip = target?.closest('[data-entity-type]') as HTMLElement | null;
    if (!chip) return;

    event.preventDefault();

    const href = chip.getAttribute('href');
    if (!href || !href.startsWith('#')) return;

    const targetId = href.substring(1);
    const targetCard = document.getElementById(targetId);
    if (!targetCard) return;

    targetCard.scrollIntoView({ behavior: 'smooth', block: 'start' });

    targetCard.classList.add(...ENTITY_HIGHLIGHT_CLASSES);
    setTimeout(() => {
      targetCard.classList.remove(...ENTITY_HIGHLIGHT_CLASSES);
    }, ENTITY_HIGHLIGHT_TIMEOUT_MS);
  };

  container.addEventListener('click', handleClick);

  return () => {
    container.removeEventListener('click', handleClick);
  };
}

function setupSpotifyEmbedHandlers(container: HTMLElement): () => void {
  const observedEmbeds = new Set<HTMLElement>();

  if (typeof IntersectionObserver === 'undefined') {
    const deferredEmbeds = getDeferredSpotifyEmbeds(container);
    deferredEmbeds.forEach((wrapper) => activateSpotifyEmbed(wrapper));
    return () => {
      deferredEmbeds.forEach((wrapper) => deactivateSpotifyEmbed(wrapper));
    };
  }

  const handleIntersection: IntersectionObserverCallback = (entries) => {
    entries.forEach((entry) => {
      const wrapper = entry.target as HTMLElement;
      if (entry.isIntersecting) {
        activateSpotifyEmbed(wrapper);
      }
    });
  };

  const observer = new IntersectionObserver(handleIntersection, SPOTIFY_INTERSECTION_OPTIONS);
  observeDeferredSpotifyEmbeds(container, observer, observedEmbeds);

  const mutationObserver = new MutationObserver(() => {
    observeDeferredSpotifyEmbeds(container, observer, observedEmbeds);
  });
  mutationObserver.observe(container, { childList: true, subtree: true });

  return () => {
    mutationObserver.disconnect();
    observer.disconnect();
    container
      .querySelectorAll<HTMLElement>(SPOTIFY_ACTIVE_SELECTOR)
      .forEach((wrapper) => deactivateSpotifyEmbed(wrapper));
  };
}

function setupSoundCloudEmbedHandlers(container: HTMLElement): () => void {
  const observedEmbeds = new Set<HTMLElement>();

  if (typeof IntersectionObserver === 'undefined') {
    const deferredEmbeds = getDeferredSoundCloudEmbeds(container);
    deferredEmbeds.forEach((wrapper) => activateSoundCloudEmbed(wrapper));
    return () => {
      deferredEmbeds.forEach((wrapper) => deactivateSoundCloudEmbed(wrapper));
    };
  }

  const handleIntersection: IntersectionObserverCallback = (entries) => {
    entries.forEach((entry) => {
      const wrapper = entry.target as HTMLElement;
      if (entry.isIntersecting) {
        activateSoundCloudEmbed(wrapper);
      }
    });
  };

  const observer = new IntersectionObserver(handleIntersection, SOUNDCLOUD_INTERSECTION_OPTIONS);
  observeDeferredSoundCloudEmbeds(container, observer, observedEmbeds);

  const mutationObserver = new MutationObserver(() => {
    observeDeferredSoundCloudEmbeds(container, observer, observedEmbeds);
  });
  mutationObserver.observe(container, { childList: true, subtree: true });

  return () => {
    mutationObserver.disconnect();
    observer.disconnect();
    container
      .querySelectorAll<HTMLElement>(SOUNDCLOUD_ACTIVE_SELECTOR)
      .forEach((wrapper) => deactivateSoundCloudEmbed(wrapper));
  };
}

export default PulseScriptRenderer;
