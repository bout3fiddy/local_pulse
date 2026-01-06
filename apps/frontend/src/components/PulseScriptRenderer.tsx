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
const SPOTIFY_IFRAME_ALLOW =
  'autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture';
const SPOTIFY_IFRAME_TITLE = 'Spotify player';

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

  const deactivateEmbed = (wrapper: HTMLElement) => {
    const iframe = wrapper.querySelector('iframe');
    if (iframe) {
      iframe.remove();
    }
    wrapper.classList.remove('expanded-spotify-embed--active');
  };

  const getEmbedHeight = (wrapper: HTMLElement) => {
    if (wrapper.classList.contains('expanded-spotify-embed--compact')) {
      return SPOTIFY_COMPACT_HEIGHT;
    }
    if (wrapper.classList.contains('expanded-spotify-embed--entity')) {
      return SPOTIFY_ENTITY_HEIGHT;
    }
    return SPOTIFY_FULL_HEIGHT;
  };

  const activateEmbed = (wrapper: HTMLElement) => {
    if (!wrapper.classList.contains('expanded-spotify-embed--active')) {
      const embedUrl = wrapper.getAttribute('data-embed-url');
      if (!embedUrl || !isAllowedIframeSource(embedUrl)) return;

      const iframe = document.createElement('iframe');
      iframe.setAttribute('src', embedUrl);
      iframe.setAttribute('width', '100%');
      iframe.setAttribute('height', getEmbedHeight(wrapper).toString());
      iframe.setAttribute('frameborder', '0');
      iframe.setAttribute('allow', SPOTIFY_IFRAME_ALLOW);
      iframe.setAttribute('loading', 'lazy');
      iframe.setAttribute('title', SPOTIFY_IFRAME_TITLE);

      wrapper.appendChild(iframe);
      wrapper.classList.add('expanded-spotify-embed--active');
    }

    const existingIndex = activeEmbeds.indexOf(wrapper);
    if (existingIndex >= 0) {
      activeEmbeds.splice(existingIndex, 1);
    }
    activeEmbeds.push(wrapper);

    while (activeEmbeds.length > MAX_ACTIVE_SPOTIFY_EMBEDS) {
      const oldest = activeEmbeds.shift();
      if (oldest) {
        deactivateEmbed(oldest);
      }
    }
  };

  const handleClick = (event: MouseEvent) => {
    const target = event.target as HTMLElement | null;
    const trigger = target?.closest('.spotify-embed-trigger') as HTMLElement | null;
    if (!trigger) return;

    const wrapper = trigger.closest('.expanded-spotify-embed') as HTMLElement | null;
    if (!wrapper) return;

    event.preventDefault();
    activateEmbed(wrapper);
  };

  container.addEventListener('click', handleClick);

  return () => {
    container.removeEventListener('click', handleClick);
    activeEmbeds.forEach((wrapper) => deactivateEmbed(wrapper));
  };
}

export default PulseScriptRenderer;
