import { createEffect, createMemo, onCleanup, onMount } from 'solid-js';
import DOMPurify from 'dompurify';
import { renderDocument, type RenderOptions } from '@/lib/pulse-script/interpreter';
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
    'colspan', 'rowspan',
    'allow', 'allowfullscreen', 'frameborder',
  ],
  ADD_TAGS: ['iframe'],
  ADD_ATTR: ['target', 'allow', 'allowfullscreen', 'frameborder'],
};

const ALLOWED_IFRAME_SOURCES = [
  /^https?:\/\/open\.spotify\.com\/embed\//i,
  /^https?:\/\/(www\.)?youtube\.com\/embed\//i,
  /^https?:\/\/youtu\.be\//i,
];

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
      const cleanup = setupEntityHandlers(containerRef);
      onCleanup(cleanup);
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

export default PulseScriptRenderer;
