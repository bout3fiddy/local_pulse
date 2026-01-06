import { createEffect, createMemo, onCleanup, onMount } from 'solid-js';
import DOMPurify from 'dompurify';
import { renderDocument, type RenderOptions } from '@/lib/pulse-script/interpreter';
import {
  SPOTIFY_COMPACT_HEIGHT,
  SPOTIFY_ENTITY_HEIGHT,
  SPOTIFY_FULL_HEIGHT,
} from '@/lib/pulse-script/embeds';
import { sanitizeUrl } from '@/lib/pulse-script/utils';

interface PulseScriptRendererProps {
  markdown: string;
  class?: string;
  venueMapsUrl?: string;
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
    'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'br', 'hr', 'div', 'span',
    'ul', 'ol', 'li',
    'strong', 'b', 'em', 'i', 'u', 's', 'strike', 'code', 'pre', 'blockquote',
    'a', 'img',
    'table', 'thead', 'tbody', 'tr', 'th', 'td',
    'iframe',
  ],
  ALLOWED_ATTR: [
    'class', 'id', 'title', 'href', 'target', 'rel',
    'data-entity-type', 'data-entity-name', 'data-event-type',
    'src', 'alt', 'width', 'height', 'loading',
    'data-origin', 'data-field',
    'data-embed-provider', 'data-embed-url',
    'colspan', 'rowspan',
    'allow', 'frameborder',
  ],
  ADD_TAGS: ['iframe'],
  ADD_ATTR: ['target', 'allow', 'frameborder'],
};

const ALLOWED_IFRAME_SOURCES = [
  /^https?:\/\/open\.spotify\.com\/embed\//i,
  /^https?:\/\/(www\.)?youtube\.com\/embed\//i,
  /^https?:\/\/youtu\.be\//i,
];

const MAX_ACTIVE_SPOTIFY_EMBEDS = 2;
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
    iframe.remove();
  }
  wrapper.classList.remove('expanded-spotify-embed--active');
}

function removeFromActiveEmbeds(activeEmbeds: HTMLElement[], wrapper: HTMLElement): void {
  const existingIndex = activeEmbeds.indexOf(wrapper);
  if (existingIndex >= 0) {
    activeEmbeds.splice(existingIndex, 1);
  }
}

function activateSpotifyEmbed(wrapper: HTMLElement, activeEmbeds: HTMLElement[]): void {
  if (!wrapper.classList.contains('expanded-spotify-embed--active')) {
    const embedUrl = wrapper.getAttribute('data-embed-url');
    if (!embedUrl || !isAllowedIframeSource(embedUrl)) return;

    const iframe = document.createElement('iframe');
    iframe.setAttribute('src', embedUrl);
    iframe.setAttribute('width', '100%');
    iframe.setAttribute('height', getSpotifyEmbedHeight(wrapper).toString());
    iframe.setAttribute('frameborder', '0');
    iframe.setAttribute('allow', SPOTIFY_IFRAME_ALLOW);
    iframe.setAttribute('loading', 'lazy');
    iframe.setAttribute('title', SPOTIFY_IFRAME_TITLE);

    wrapper.appendChild(iframe);
    wrapper.classList.add('expanded-spotify-embed--active');
  }

  removeFromActiveEmbeds(activeEmbeds, wrapper);
  activeEmbeds.push(wrapper);

  while (activeEmbeds.length > MAX_ACTIVE_SPOTIFY_EMBEDS) {
    const oldest = activeEmbeds.shift();
    if (oldest) {
      deactivateSpotifyEmbed(oldest);
    }
  }
}

function observeDeferredSpotifyEmbeds(
  container: HTMLElement,
  observer: IntersectionObserver,
  observedEmbeds: Set<HTMLElement>
): void {
  const deferredEmbeds = container.querySelectorAll<HTMLElement>('.expanded-spotify-embed--deferred');
  deferredEmbeds.forEach((wrapper) => {
    if (observedEmbeds.has(wrapper)) return;
    observer.observe(wrapper);
    observedEmbeds.add(wrapper);
  });
}

function PulseScriptRenderer(props: PulseScriptRendererProps) {
  let containerRef: HTMLDivElement | undefined;

  const renderedHtml = createMemo(() => {
    if (!props.markdown) return '';
    const options: RenderOptions = { compact: props.compact };
    const rawHtml = renderDocument(props.markdown, options);
    return sanitizePulseScriptHtml(rawHtml);
  });

  onMount(() => {
    if (containerRef) {
      const cleanupEntity = setupEntityHandlers(containerRef);
      const cleanupEmbeds = setupSpotifyEmbedHandlers(containerRef);
      onCleanup(() => {
        cleanupEntity();
        cleanupEmbeds();
      });
    }
  });

  createEffect(() => {
    const mapsUrl = props.venueMapsUrl;
    if (!containerRef || !mapsUrl) return;
    const safeUrl = sanitizeUrl(mapsUrl);
    if (!safeUrl) return;
    const links = containerRef.querySelectorAll<HTMLAnchorElement>('.expanded-venue-address-link');
    links.forEach((link) => {
      if (link.getAttribute('href') !== safeUrl) {
        link.setAttribute('href', safeUrl);
      }
    });
  });

  return (
    <div
      ref={containerRef}
      class={`pulse-script-rendered ${props.class ?? ''}`}
      innerHTML={renderedHtml()}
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

    targetCard.classList.add('ring-2', 'ring-accent-gold');
    setTimeout(() => {
      targetCard.classList.remove('ring-2', 'ring-accent-gold');
    }, 2000);
  };

  container.addEventListener('click', handleClick);

  return () => {
    container.removeEventListener('click', handleClick);
  };
}

function setupSpotifyEmbedHandlers(container: HTMLElement): () => void {
  const activeEmbeds: HTMLElement[] = [];
  const observedEmbeds = new Set<HTMLElement>();

  if (typeof IntersectionObserver === 'undefined') {
    const deferredEmbeds = container.querySelectorAll<HTMLElement>('.expanded-spotify-embed--deferred');
    deferredEmbeds.forEach((wrapper) => activateSpotifyEmbed(wrapper, activeEmbeds));
    return () => {
      activeEmbeds.forEach((wrapper) => deactivateSpotifyEmbed(wrapper));
    };
  }

  const handleIntersection: IntersectionObserverCallback = (entries) => {
    entries.forEach((entry) => {
      const wrapper = entry.target as HTMLElement;
      if (entry.isIntersecting) {
        activateSpotifyEmbed(wrapper, activeEmbeds);
        return;
      }
      deactivateSpotifyEmbed(wrapper);
      removeFromActiveEmbeds(activeEmbeds, wrapper);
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
    activeEmbeds.forEach((wrapper) => deactivateSpotifyEmbed(wrapper));
  };
}

export default PulseScriptRenderer;
