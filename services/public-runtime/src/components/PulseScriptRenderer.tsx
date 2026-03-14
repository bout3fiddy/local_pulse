import { createEffect, createMemo, createSignal, onCleanup } from 'solid-js';
import DOMPurifyLib from 'dompurify';
import {
  COMPACT_MOBILE_MEDIA_QUERY,
  ENTITY_HIGHLIGHT_CLASSES,
  ENTITY_HIGHLIGHT_TIMEOUT_MS,
  PULSE_SCRIPT_ALLOWED_IFRAME_SOURCES,
  PULSE_SCRIPT_DOMPURIFY_CONFIG,
  SOUNDCLOUD_ACTIVE_SELECTOR,
  SOUNDCLOUD_EMBED_SELECTOR,
  SOUNDCLOUD_IFRAME_ALLOW,
  SOUNDCLOUD_IFRAME_TITLE,
  SOUNDCLOUD_INTERSECTION_OPTIONS,
  SPOTIFY_ACTIVE_SELECTOR,
  SPOTIFY_EMBED_SELECTOR,
  SPOTIFY_IFRAME_ALLOW,
  SPOTIFY_IFRAME_TITLE,
  SPOTIFY_INTERSECTION_OPTIONS,
} from '@/content/pulse-script/rendererConfig';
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
  /**
   * Skip entity card rendering. Used by EventPage where entities are
   * rendered as structured components from EventDetail data.
   */
  skipEntities?: boolean;
}

type SanitizedPulseScriptHtml = string & { readonly __sanitizedPulseScriptHtml: true };

const EMPTY_SANITIZED_HTML = '' as SanitizedPulseScriptHtml;

interface DeferredEmbedObserverOptions {
  deferredSelector: string;
  activeSelector: string;
  intersectionOptions: IntersectionObserverInit;
  activate: (wrapper: HTMLElement) => void;
  deactivate: (wrapper: HTMLElement) => void;
}

interface RenderedPulseScriptFeatures {
  hasEntityLinks: boolean;
  hasSpotifyEmbeds: boolean;
  hasSoundCloudEmbeds: boolean;
}

function isAllowedIframeSource(src: string): boolean {
  return PULSE_SCRIPT_ALLOWED_IFRAME_SOURCES.some((pattern) => pattern.test(src));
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

function sanitizePulseScriptHtml(rawHtml: string): SanitizedPulseScriptHtml {
  const sanitized = DOMPurifyLib.sanitize(rawHtml, PULSE_SCRIPT_DOMPURIFY_CONFIG);
  return stripUnapprovedIframes(sanitized) as SanitizedPulseScriptHtml;
}

function applySanitizedPulseScriptHtml(
  container: HTMLElement,
  html: SanitizedPulseScriptHtml
): void {
  container.innerHTML = html;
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

function queryDeferredEmbeds(
  container: HTMLElement,
  selector: string
): NodeListOf<HTMLElement> {
  return container.querySelectorAll<HTMLElement>(selector);
}

function observeDeferredEmbeds(
  deferredEmbeds: NodeListOf<HTMLElement>,
  observer: IntersectionObserver,
  observedEmbeds: Set<HTMLElement>
): void {
  deferredEmbeds.forEach((wrapper) => {
    if (observedEmbeds.has(wrapper)) return;
    observer.observe(wrapper);
    observedEmbeds.add(wrapper);
  });
}

function setupDeferredEmbedObserver(
  container: HTMLElement,
  options: DeferredEmbedObserverOptions
): () => void {
  if (typeof IntersectionObserver === 'undefined') {
    const deferredEmbeds = queryDeferredEmbeds(container, options.deferredSelector);
    deferredEmbeds.forEach((wrapper) => options.activate(wrapper));
    return () => {
      deferredEmbeds.forEach((wrapper) => options.deactivate(wrapper));
    };
  }

  const observedEmbeds = new Set<HTMLElement>();
  const handleIntersection: IntersectionObserverCallback = (entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      options.activate(entry.target as HTMLElement);
    });
  };
  const observer = new IntersectionObserver(
    handleIntersection,
    options.intersectionOptions
  );
  const observeCurrentDeferredEmbeds = () => {
    observeDeferredEmbeds(
      queryDeferredEmbeds(container, options.deferredSelector),
      observer,
      observedEmbeds
    );
  };
  observeCurrentDeferredEmbeds();

  const mutationObserver = new MutationObserver(observeCurrentDeferredEmbeds);
  mutationObserver.observe(container, { childList: true, subtree: true });

  return () => {
    mutationObserver.disconnect();
    observer.disconnect();
    container
      .querySelectorAll<HTMLElement>(options.activeSelector)
      .forEach((wrapper) => options.deactivate(wrapper));
  };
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
  let lastAppliedHtml = EMPTY_SANITIZED_HTML;
  let lastRenderWasCompactMobile = false;

  const renderedHtml = createMemo(() => {
    if (!props.markdown) return EMPTY_SANITIZED_HTML;
    const options: RenderOptions = { compact: props.compact, skipEntities: props.skipEntities, venueOverride: props.venueOverride };
    const rawHtml = renderDocument(props.markdown, options);
    return sanitizePulseScriptHtml(rawHtml);
  });

  const renderedFeatures = createMemo<RenderedPulseScriptFeatures>(() => {
    const html = renderedHtml();
    if (!html) {
      return {
        hasEntityLinks: false,
        hasSpotifyEmbeds: false,
        hasSoundCloudEmbeds: false,
      };
    }

    return {
      hasEntityLinks: html.includes('data-entity-type'),
      hasSpotifyEmbeds: html.includes('expanded-spotify-embed--deferred'),
      hasSoundCloudEmbeds: html.includes('expanded-soundcloud-embed--deferred'),
    };
  });

  createEffect(() => {
    const container = containerRef();
    if (!container) return;

    const nextHtml = renderedHtml();
    const shouldTruncate = shouldTruncateCompactMobileContent(props.compact);
    const shouldResetTruncation = lastRenderWasCompactMobile && !shouldTruncate;
    if (nextHtml !== lastAppliedHtml || shouldResetTruncation) {
      applySanitizedPulseScriptHtml(container, nextHtml);
      lastAppliedHtml = nextHtml;
    }

    if (shouldTruncate) {
      truncateCompactMobileContent(container);
    }
    lastRenderWasCompactMobile = shouldTruncate;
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
    const features = renderedFeatures();

    const cleanupEntity = features.hasEntityLinks ? setupEntityHandlers(container) : () => undefined;
    const cleanupEmbeds = features.hasSpotifyEmbeds ? setupSpotifyEmbedHandlers(container) : () => undefined;
    const cleanupSoundCloud = features.hasSoundCloudEmbeds
      ? setupSoundCloudEmbedHandlers(container)
      : () => undefined;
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
  return setupDeferredEmbedObserver(container, {
    deferredSelector: SPOTIFY_EMBED_SELECTOR,
    activeSelector: SPOTIFY_ACTIVE_SELECTOR,
    intersectionOptions: SPOTIFY_INTERSECTION_OPTIONS,
    activate: activateSpotifyEmbed,
    deactivate: deactivateSpotifyEmbed,
  });
}

function setupSoundCloudEmbedHandlers(container: HTMLElement): () => void {
  return setupDeferredEmbedObserver(container, {
    deferredSelector: SOUNDCLOUD_EMBED_SELECTOR,
    activeSelector: SOUNDCLOUD_ACTIVE_SELECTOR,
    intersectionOptions: SOUNDCLOUD_INTERSECTION_OPTIONS,
    activate: activateSoundCloudEmbed,
    deactivate: deactivateSoundCloudEmbed,
  });
}

export default PulseScriptRenderer;
