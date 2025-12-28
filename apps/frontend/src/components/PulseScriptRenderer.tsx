import { createMemo, onMount, onCleanup } from 'solid-js';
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
    return renderDocument(props.markdown);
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
