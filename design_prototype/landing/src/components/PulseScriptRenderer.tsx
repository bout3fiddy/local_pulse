import { createMemo, onMount } from 'solid-js';
import DOMPurify from 'dompurify';
import { renderDocument } from '../lib/pulse-script/interpreter';

interface PulseScriptRendererProps {
  markdown: string;
  class?: string;
}

const DOMPURIFY_CONFIG: DOMPurify.Config = {
  ALLOWED_TAGS: [
    'h2', 'h3', 'p', 'br', 'hr', 'div', 'span',
    'ul', 'ol', 'li',
    'a', 'code', 'pre',
  ],
  ALLOWED_ATTR: [
    'class', 'href', 'target', 'rel',
    'data-entity-type', 'data-entity-name',
    'data-field',
  ],
};

export default function PulseScriptRenderer(props: PulseScriptRendererProps) {
  let containerRef: HTMLDivElement | undefined;

  const renderedHtml = createMemo(() => {
    const rawHtml = renderDocument(props.markdown);
    return DOMPurify.sanitize(rawHtml, DOMPURIFY_CONFIG);
  });

  onMount(() => {
    if (!containerRef) return;

    const chips = containerRef.querySelectorAll('[data-entity-type]');
    chips.forEach(chip => {
      (chip as HTMLElement).style.cursor = 'pointer';

      chip.addEventListener('click', (e) => {
        e.preventDefault();

        const href = chip.getAttribute('href');
        if (!href || !href.startsWith('#')) return;

        const targetId = href.slice(1);
        const target = document.getElementById(targetId);
        if (!target) return;

        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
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
