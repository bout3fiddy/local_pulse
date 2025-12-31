import { marked } from 'marked';
import { createRenderer } from './renderer';
import { parseDocument, isVenueEntity, extractOrigin, injectInlineGenreTags } from './parser';
import { escapeHtml } from './utils';

export { parseDocument } from './parser';
export type { ParsedDocument } from './types';

export function render(markdown: string): string {
  if (!markdown) return '<p class="expanded-event-description">No content available</p>';

  const renderer = createRenderer();

  marked.use({
    renderer,
    gfm: true,
    breaks: false,
  });

  return marked.parse(markdown) as string;
}

export function renderDocument(markdown: string): string {
  const { main, entities } = parseDocument(markdown);

  let html = render(main);

  entities.forEach(entity => {
    if (isVenueEntity(entity.content)) {
      return;
    }

    const enhancedContent = injectInlineGenreTags(entity.content);
    const origin = extractOrigin(entity.content);

    const nameMatch = entity.content.match(/^#\s*(.+)$/m);
    const displayName = nameMatch ? nameMatch[1].trim() : entity.name;
    const anchorId = entity.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

    html += `<div class="expanded-entity-card" id="entity-${escapeHtml(anchorId)}">`;

    html += `<div class="expanded-entity-title-row">`;
    html += `<h2 class="expanded-event-title">◆ ${escapeHtml(displayName.toUpperCase())}</h2>`;
    if (origin) {
      html += `<span class="expanded-entity-location">• ${escapeHtml(origin)}</span>`;
    }
    html += `</div>`;

    const contentWithoutTitle = enhancedContent.replace(/^#\s*.+$/m, '');
    html += render(contentWithoutTitle);
    html += '</div>';
  });

  return html;
}

export const PulseInterpreter = {
  render,
  renderDocument,
  parseDocument,
};
