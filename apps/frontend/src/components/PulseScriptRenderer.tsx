import { createMemo, onMount, onCleanup } from 'solid-js';
import DOMPurify from 'dompurify';
import { renderDocument } from '@/lib/pulse-script/interpreter';

interface PulseScriptRendererProps {
  markdown: string;
  class?: string;
}

/**
 * Renders Pulse Script (enhanced Markdown) content.
 * 
 * Uses the PulseInterpreter to transform Markdown with entity references,
 * embeds (Spotify/YouTube), smart lists, and styled elements.
 */
function PulseScriptRenderer(props: PulseScriptRendererProps) {
  let containerRef: HTMLDivElement | undefined;

  const renderedHtml = createMemo(() => {
    if (!props.markdown) return '';
    const rawHtml = renderDocument(props.markdown);
    // Sanitize HTML to prevent XSS attacks (defense in depth)
    // Server-side sanitization happens before storage, but marked.parse()
    // can create new HTML from markdown syntax, requiring client-side sanitization
    return DOMPurify.sanitize(rawHtml, {
      USE_PROFILES: { html: true },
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
      ALLOWED_URI_REGEXP: /^(?:(?:https?|mailto):|[^a-z]|[a-z+.-]+(?:[^a-z+.\-:]|$))/i,
      ADD_ATTR: ['target'],
    });
  });

  onMount(() => {
    if (containerRef) {
      setupEntityHandlers(containerRef);
    }
  });

  onCleanup(() => {
    // Cleanup if needed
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
          
          // Highlight effect
          targetCard.classList.add('ring-2', 'ring-accent-cyan');
          setTimeout(() => {
            targetCard.classList.remove('ring-2', 'ring-accent-cyan');
          }, 2000);
        }
      }
    });
  });
}

export default PulseScriptRenderer;
