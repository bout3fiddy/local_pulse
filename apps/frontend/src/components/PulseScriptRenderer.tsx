import { createMemo, onMount } from 'solid-js';
import DOMPurify from 'dompurify';
import { renderDocument, type RenderOptions } from '@/lib/pulse-script/interpreter';

interface PulseScriptRendererProps {
  markdown: string;
  class?: string;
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
    'data-entity-type', 'data-entity-name',
    'src', 'alt', 'width', 'height', 'loading',
    'style', 'data-origin', 'data-field',
    'colspan', 'rowspan',
    'allow', 'allowfullscreen', 'frameborder',
  ],
  ADD_TAGS: ['iframe'],
  ADD_ATTR: ['target', 'allow', 'allowfullscreen', 'frameborder'],
};

function PulseScriptRenderer(props: PulseScriptRendererProps) {
  let containerRef: HTMLDivElement | undefined;

  const renderedHtml = createMemo(() => {
    if (!props.markdown) return '';
    const options: RenderOptions = { compact: props.compact };
    const rawHtml = renderDocument(props.markdown, options);
    return DOMPurify.sanitize(rawHtml, DOMPURIFY_CONFIG);
  });

  onMount(() => {
    if (containerRef) {
      setupEntityHandlers(containerRef);
    }
  });

  return (
    <div
      ref={containerRef}
      class={`pulse-script-rendered ${props.class ?? ''}`}
      innerHTML={renderedHtml()}
    />
  );
}

function setupEntityHandlers(container: HTMLElement): void {
  const chips = container.querySelectorAll('[data-entity-type]');

  chips.forEach(chip => {
    (chip as HTMLElement).style.cursor = 'pointer';

    chip.addEventListener('click', (e) => {
      e.preventDefault();

      const href = chip.getAttribute('href');
      if (href && href.startsWith('#')) {
        const targetId = href.substring(1);
        const targetCard = document.getElementById(targetId);
        if (targetCard) {
          targetCard.scrollIntoView({ behavior: 'smooth', block: 'start' });

          targetCard.classList.add('ring-2', 'ring-accent-gold');
          setTimeout(() => {
            targetCard.classList.remove('ring-2', 'ring-accent-gold');
          }, 2000);
        }
      }
    });
  });
}

export default PulseScriptRenderer;
