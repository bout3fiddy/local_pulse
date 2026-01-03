import { marked } from 'marked';
import { createRenderer, createRenderContext, type RenderOptions, type RenderContext } from './renderer';
import { parseDocument, isVenueEntity, extractOrigin, injectInlineGenreTags } from './parser';
import { escapeHtml } from './utils';

export { parseDocument } from './parser';
export type { ParsedDocument } from './types';
export type { RenderOptions } from './renderer';

/**
 * Groups consecutive social icon links into a flex container for horizontal display.
 * This handles the case where multiple social links on separate lines would otherwise
 * render as stacked block elements.
 */
function groupConsecutiveSocialLinks(html: string): string {
  // Match sequences of consecutive social icon links (with optional whitespace between them)
  // and wrap them in a container div
  return html.replace(
    /(<a[^>]*class="[^"]*expanded-social-icon-link[^"]*"[^>]*>.*?<\/a>\s*)+/g,
    (match) => {
      const trimmed = match.trim();
      // Only wrap if there are multiple links
      if ((trimmed.match(/<a[^>]*expanded-social-icon-link/g) || []).length > 1) {
        return `<div class="expanded-social-links-row">${trimmed}</div>`;
      }
      return trimmed;
    }
  );
}

/**
 * Internal render function that accepts an existing context for state sharing.
 * Used by renderDocument to share Spotify deduplication state across main + entities.
 */
function renderWithContext(markdown: string, context: RenderContext): string {
  if (!markdown) return '<p class="expanded-event-description">No content available</p>';

  const renderer = createRenderer(context);

  marked.use({
    renderer,
    gfm: true,
    breaks: false,
  });

  return marked.parse(markdown) as string;
}

export function render(markdown: string, options: RenderOptions = {}): string {
  const context = createRenderContext(options);
  return renderWithContext(markdown, context);
}

export function renderDocument(markdown: string, options: RenderOptions = {}): string {
  const { main, entities } = parseDocument(markdown);

  // Create a SINGLE shared context for the entire document.
  // This enables Spotify embed deduplication across main content and all entity cards.
  const sharedContext = createRenderContext(options);

  let html = renderWithContext(main, sharedContext);

  // In compact mode, skip entity cards entirely (they're for full expansion)
  if (options.compact) {
    return html;
  }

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
    // Use sharedContext so Spotify IDs rendered in main are skipped in entities
    const entityContent = groupConsecutiveSocialLinks(renderWithContext(contentWithoutTitle, sharedContext));
    html += entityContent;
    html += '</div>';
  });

  return html;
}

export const PulseInterpreter = {
  render,
  renderDocument,
  parseDocument,
};
